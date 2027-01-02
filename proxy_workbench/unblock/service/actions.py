"""Every action of `POST /api/unblock` and of the command line, with the fields it accepts.

A plain action answers at once. A job runs on the loop of the service and the
answer is its id. A few jobs keep the answer in the reply, because it is private
or because the page needs it to go on: these hold the request, are visible and
can be cancelled in the list of jobs. With `"async": true` they return the id as
well, and `answer` gives the private part once.

Imports are written inside the functions: a module loads when it is first used,
and a packaged application still finds every name. The actions about files, servers,
programs and the network around are in the modules imported below.
"""
from __future__ import annotations

import asyncio
import re
import threading

# noqa: F401  (they register more)
from . import (
    auto as service_auto, check as service_check, countries as service_countries, devices as service_devices,
    files as service_files,
    game as service_game,
    guard as service_guard, many as service_many, moving as service_moving,
    network as service_network, programs as service_programs, proxies as service_proxies, servers as service_servers,
    shield as service_shield, sites as service_sites, stay as service_stay, strange as service_strange, truth as service_truth,
    undo as service_undo,
)
from .checkup import (  # noqa: F401
    asked_page as service_asked_page, desktop_way as service_desktop_way, repair as service_repair,
)
from .incoming import (  # noqa: F401
    kit as service_kit, open_link as service_open_link, openvpn_file as service_openvpn_file,
    wireguard_conf as service_wireguard_conf,
)
from ..nodes import vault_actions as service_vault
from ..nodes.model import MAX_NAME, UnblockError
from ..servers import ikev2_actions as service_ikev2, strong_actions as service_strong
from ..sharing import family_actions, family_lan, family_page, home_exit_actions  # noqa: F401  (register their panels)
from .jobs import action, answer, blocking, job
from .connection import KEPT, WITHOUT_SERVER, broken_promise, everywhere
from .controls import (  # noqa: F401
    ended as service_ended, pause as service_pause, previous as service_previous, usual as service_usual, visited as service_visited,
)
from .one_site import first_way as service_first_way, fit as service_fit, fit_more as service_fit_more  # noqa: F401
from ..sharing import homepc as service_homepc  # noqa: F401  (registers its panel too)
from proxy_workbench.vpn.home import manager as service_home_gateway  # noqa: F401  (a TV or a console behind this computer)
from .rules import APPS, clean_apps_mode, clean_programs, clean_site_countries
from .tools import Tool, agreed, given, stopper


# State, keys and subscriptions ------------------------------------------------

@action('state')
def state(service):
    import sys
    if service.application is not None:
        service.warm_up()
    result = dict(service.state(), ended=service_ended.view(service))
    result['tools']['links'] = service_open_link.view()
    if sys.platform == 'win32' and service.application is not None:
        from proxy_workbench.vpn.windows.hotspot import panel
        if spot := panel(service):
            result['tools']['winhot'] = spot.view()
    if (way := service_desktop_way.view()) is not None:
        result['desktop_way'] = way
    return result


@action('winhot', local=True, operation=str)
def winhot(service, operation):
    from proxy_workbench.vpn.windows.hotspot import change
    return change(service, operation)


@action('nearby.status')
def nearby_status(service):
    from ..connection import nearby
    return dict(mode=nearby.mode(service), printer=nearby.printer(service))


@job('nearby.check', key='nearby', wait=True, agree=bool)
async def nearby_check(service, job, agree):
    from ..connection import nearby
    return await nearby.check(service, job, agree)


@job('nearby.change', key='nearby', wait=True, choice=str, agree=bool, confirm=(str, None))
async def nearby_change(service, job, choice, agree, confirm):
    from ..connection import nearby
    return await nearby.change(service, choice, agree, confirm)


@job('tvinstall.find', wait=True, key='tvinstall', consent=(bool, False))
async def find_tv(service, job, consent):
    from proxy_workbench.integrations import android_tv
    return await android_tv.find(service, job, consent)


@job('tvinstall.install', key='tvinstall', address=str, confirm=str, pair_port=(int, 0), code=(str, ''))
async def install_tv(service, job, address, confirm, pair_port, code):
    from proxy_workbench.integrations import android_tv
    return await android_tv.install(service, job, address, confirm, pair_port, code)


@action('add', local=True, text=str, kind=(str, None))
def add(service, text, kind):
    """Save keys, links and proxies. A plain `host:port` does not say its kind: `detecting` is the job that asks it.

    Proxies are read in the spelling of the seller, see `proxy_lines`, and a kind that is named there is not asked for.
    What stays unclear is sent again with `kind`: `socks5`, `http` or `https`.
    """
    from ..nodes.proxy_lines import split_plain
    if kind not in (None, 'socks5', 'http', 'https'):
        raise UnblockError('invalid_request')
    rows, refused, rest = split_plain(text)
    reply = dict(added=0, duplicates=0, subscriptions=[], detecting=None,
                 skipped=[dict(line=item.line, code=item.code) for item in refused])
    if rest.strip() or not rows and not refused:
        try:
            found = service.store.add_text(rest)
        except UnblockError as exc:
            if str(exc.detail).startswith('ovpn_'):         # A pasted OpenVPN file. Its reason says what to do.
                raise UnblockError(exc.detail) from None
            if exc.code != 'nothing_recognized' or not rows and not refused:
                raise
        else:
            repeated = [item for item in found.skipped if item.code == 'duplicate']
            reply.update(added=found.added, duplicates=found.known + len(repeated),
                         subscriptions=list(found.subscriptions))
            reply['skipped'] += [dict(line=item.line, code=item.code) for item in found.skipped if item not in repeated]
    # What the line itself says needs no question. "https" does: people write it for proxies that open HTTPS sites.
    clear = lambda row: bool(kind) or row.kind not in (None, 'https')       # noqa: E731
    sure, rows = [row for row in rows if clear(row)], [row for row in rows if not clear(row)]
    if sure:
        pairs = [(row, service_proxies.plain_node(row, kind if row.kind in (None, 'https') else row.kind)) for row in sure]
        nodes = [node for _, node in pairs]
        known = {node.key for node in service.store.nodes(enabled=None)}
        reply['added'] += len({node.key for node in nodes} - known)
        reply['duplicates'] += len({node.key for node in nodes} & known)
        service_proxies.save(service, nodes)
        service_proxies.promised(service, pairs)
    if rows:
        found = service.jobs.start('proxies.detect', lambda job: service_proxies.detect(service, job, rows))
        reply['detecting'] = found.id
    service.connection.renew()
    return reply


async def _refresh(service, only):
    rows = await service.store.refresh(service.fetch(), only=only)
    if any(row.added or row.removed for row in rows):
        service.connection.renew()
    return rows


#: The address answers and will not become a subscription later. A new one is not kept as a dead row.
_NO_SUBSCRIPTION = ('nothing_recognized', 'source_not_found', 'source_invalid', 'source_too_large')


@job('subscribe', url=str)
async def subscribe(service, job, url):
    """Save the address of a subscription and load it. A proxy in a link of Telegram looks like one and is no address."""
    from ..nodes.proxy_lines import telegram
    if row := telegram(url):
        known = len(service.entries())
        await blocking(service_proxies.save, service, [service_proxies.plain_node(row, row.kind)])
        service.connection.renew()
        return dict(id=None, added=len(service.entries()) - known, total=1)
    before = {item['id'] for item in service.store.subscriptions()}
    address = re.sub(r'^\s*http://', 'https://', url, flags=re.I)   # Many sites answer both, and only one is private.
    ident = await blocking(service.store.add_subscription, address)
    row, = await _refresh(service, [ident])
    if row.state == 'failed':
        if ident not in before and (row.code in _NO_SUBSCRIPTION or address != url):
            await blocking(service.store.remove, ident)
        if address != url:
            raise UnblockError('https_required')
        raise UnblockError(row.code)
    return dict(id=ident, added=row.added, total=row.total)


@job('refresh', id=(str, None))
async def refresh(service, job, id):
    rows = await _refresh(service, None if id is None else [id])
    failed = [dict(id=row.id, code=row.code) for row in rows if row.state == 'failed']
    if failed and len(failed) == len(rows):
        raise UnblockError(failed[0]['code'])
    return dict(updated=len(rows) - len(failed), failed=failed, added=sum(row.added for row in rows),
                removed=sum(row.removed for row in rows))


@action('remove', ids=(list, None), subscription=(str, None), confirmed=(bool, False))
def remove(service, ids, subscription, confirmed):
    if (ids is None) == (subscription is None):
        raise UnblockError('invalid_request')
    targets = [subscription] if ids is None else ids
    chain = service.options()['chain']
    if chain and not confirmed:
        # The store accepts both full keys and public ids, and a subscription can take its servers with it.
        chosen = {ident[:16] for ident in chain}
        removing = set(targets)
        if any(ident[:16] in chosen for ident in targets) or any(
                row['id'] in chosen and not entry.manual and not entry.groups and entry.subscriptions
                and removing.issuperset(entry.subscriptions) for entry, row in service.entries()):
            raise UnblockError('server_in_chain')
    before = {public['id'] for _, public in service.entries()}
    count = service.store.remove(*targets)
    kept = {public['id'] for _, public in service.entries()}
    for name in ('names', 'promised', 'seen'):
        if values := service.private.get(name, {}):
            service.private.set(**{name: {ident: value for ident, value in values.items() if ident in kept}})
    # Also those that a subscription has taken along. What the reserve still has is tried again, unless he does not want it.
    away = service_countries._banned_keys(service)
    gone = before - kept - {node.key[:16] for node in service.reserve.nodes() if node.key not in away}
    service.opened.drop(gone)
    service.hours.drop(gone)
    if ids and service.private.get('selected') in ids:
        service.private.forget('selected')
    service.guard.parted()
    service.connection.renew()
    return dict(removed=count)


@action('enable', ids=list, enabled=bool)
def enable(service, ids, enabled):
    service.store.enable(*ids, enabled=enabled)
    if not enabled:
        service.guard.parted()
    service.connection.renew()


@action('rename', id=str, name=str)
def rename(service, id, name):
    service.find(id)
    label = ' '.join(''.join(c if c.isprintable() else ' ' for c in name).split())[:MAX_NAME]
    if not label:
        raise UnblockError('invalid_name')
    service.private.set(names={**service.private.get('names', {}), id: label})
    service.connection.renew()


@job('test', ids=(list, None))
async def test(service, job, ids):
    """Measure nodes with temporary cores. The results reach the list while the job runs."""
    from ..connection import controller
    nodes = service.usable(True) if ids is None else [service.find(ident) for ident in ids]
    if not nodes:
        raise UnblockError('no_nodes')
    if not (nodes := service.shield.unseen(nodes)):
        raise UnblockError('shield_on')
    job.progress(0, len(nodes))
    await blocking(service.shield.met.ask, nodes)
    lock, fresh = threading.Lock(), []

    def found(row):
        with lock:
            fresh.append(row)
        job.progress(job.done + 1)

    def flush():
        with lock:
            rows, fresh[:] = list(fresh), []
        service.remember(rows)

    options = {'url': service.extra['test_url']} if 'test_url' in service.extra else {}
    task = asyncio.ensure_future(blocking(controller.check, service.data, nodes, parallel=96, on_result=found,
                                          cancelled=job.stopped, **options))
    try:
        while not (await asyncio.wait({task}, timeout=1))[0]:
            await blocking(flush)
        rows = task.result()
    finally:
        task.cancel()
        await blocking(flush)
    exact = await service_proxies.explain(service, rows, job.stopped)
    await blocking(service.remember, [row for row, old in zip(exact, rows) if row is not old])
    return dict(ok=sum(row.ok for row in rows), failed=sum(not row.ok for row in rows))


# The connection ---------------------------------------------------------------

_SETTINGS = dict(mode=(str, None), strategy=(str, None), domains=(list, None), direct_domains=(list, None),
                 chain=(list, None), system_proxy=(bool, None), kill_switch=(bool, None), allow_public=(bool, None),
                 use_desync=(bool, None), must_open=(list, None), device=(bool, None), auto=(bool, None),
                 hide_address=(bool, None), country=(str, None), tell_lost=(bool, None),
                 direct_apps=(list, None), apps_mode=(str, None), avoid_countries=(list, None), use_tor=(bool, None), use_warp=(bool, None),
                 shield=(str, None), entry_country=(str, None), own_place=(str, None), checked_only=(bool, None),
                 strange_on=(bool, None), home_off=(bool, None), weak_link=(bool, None),
                 strict_network=(bool, None), two_paths=(bool, None), site_countries=(dict, None),
                 game_mode=(bool, None), first_way=(bool, None), first_way_blocked=(bool, None))


@action('start', remember=(bool, True), without_server=(bool, False), only=(str, None), loyal=(bool, False),
        answer_ports=(list, None), listen=(dict, None), **_SETTINGS)
def start(service, remember, without_server, only, loyal, answer_ports, listen, **changes):
    """Connect, or replace the settings of a running connection.

    With `"without_server": true` the listed sites open through the DPI bypass and all others directly.
    That lasts for this connection: only the list is remembered, and a new key ends it. `only` is `found` or
    `own`, to connect through the proxies of that group and nothing else, also for this time.

    With `"remember": false` the values are for this time only, and the settings of the
    computer change only by an explicit `system_proxy` or by a choice saved earlier.

    `loyal` is for the return after a restart, which nobody has pressed: when no server of the person answers, the
    connection opens closed and asks before a stranger's server takes over.

    `answer_ports` are TCP ports of this computer that stay reachable from the internet behind the kill switch of
    Linux. `listen` is a port and a password for other devices of the network. Both last for this connection, also
    when it is changed by a later start that does not name them.
    """
    changes = given(changes)
    reached = service_auto.reached(service, {**service.options(), **changes, **(WITHOUT_SERVER if without_server else {})},
                                   answer_ports, listen)
    if 'must_open' in changes:
        changes['must_open'] = service.sites.clean(changes['must_open'])
    if 'country' in changes:
        changes['country'] = service_countries.clean(changes['country'])
    if 'direct_apps' in changes:
        changes['direct_apps'] = clean_programs(changes['direct_apps'], service.options()['direct_apps'])
    if 'apps_mode' in changes:
        changes['apps_mode'] = clean_apps_mode(changes['apps_mode'])
    if 'site_countries' in changes:
        changes['site_countries'] = clean_site_countries(changes['site_countries'])
    if only not in (None, 'found', 'own'):
        raise UnblockError('invalid_request')
    if not remember and 'system_proxy' not in {**service.private.get('options', {}), **changes}:
        changes['system_proxy'] = False
    changes = service_shield.checked(service.options(), changes)
    asked = {**service.options(changes), **reached, 'once': not remember, 'loyal': loyal,
             'apps_once': [name for name in APPS if name in changes]}
    if not without_server:
        service.connection.check_apps(asked)
    # Two servers or Tor are found by the search alone. A command for one server or none would undo that in silence.
    if asked['shield'] != 'one' and (without_server or only):
        raise UnblockError('shield_on')
    strong = asked['shield'] != 'one' and not (asked['shield'] == 'two' and changes.get('chain'))
    search = strong or asked['auto'] and not (
        without_server or only or asked['chain'] or service.usable(False, country=asked['country']))
    if not (search or asked['chain']) and changes.get('mode') == 'blocked' and changes.get('use_desync'):
        without_server = without_server or not service.usable(True)     # The same wish in the words of the settings.
    if without_server and (asked['strict_network'] or asked['game_mode']):
        raise UnblockError('invalid_mode')
    if without_server and (code := broken_promise(asked) or not remember and broken_promise(service.options())):
        raise UnblockError(code)                # Only the person can take a promise back. What runs now goes on.
    service.previous.changing(changes.get('country'))
    if remember:
        service_countries.moved(service, changes.get('country'))
    service.loop.run(service.auto.leave())
    if search:
        def commit():
            if remember:
                service.save_options(changes)
            if (asked.get('kill_switch') or asked.get('hide_address') or asked.get('strict_network')
                    or asked.get('shield', 'one') != 'one' or asked.get('chain') or asked.get('use_tor')):
                service.game.enforce_invite_protection()
            service.jobs.start('auto.start', lambda job: service.auto.work(job, asked), key='auto',
                               begun=lambda: service.promise.press(changes, once=not remember))

        if not service.accept_launch(commit):
            raise UnblockError('cancelled')
        return
    if without_server:
        domains = changes.get('domains') or (service.private.get('without_server') or {}).get('domains', [])
        service.connection.start({**service.options(changes), **WITHOUT_SERVER, 'domains': domains, **reached,
                                  'once': not remember}, pressed=changes)
        if (asked.get('kill_switch') or asked.get('hide_address') or asked.get('strict_network')
                or asked.get('shield', 'one') != 'one' or asked.get('chain') or asked.get('use_tor')):
            service.game.enforce_invite_protection()
        return service.private.set(without_server=dict(domains=domains))
    settings = {**everywhere(service.options(changes)), **reached}
    if settings['shield'] != 'one':             # An own chain at that level keeps what the level promises.
        settings = service_auto._tuned(settings)
    service.connection.start({**settings, **service.sites.steady(settings), 'only': only, 'once': not remember,
                              'loyal': loyal, 'apps_once': asked['apps_once']},
                             changes if remember else None, pressed=changes)
    if (asked.get('kill_switch') or asked.get('hide_address') or asked.get('strict_network')
            or asked.get('shield', 'one') != 'one' or asked.get('chain') or asked.get('use_tor')):
        service.game.enforce_invite_protection()


@action('save_options', **_SETTINGS)
def save_options(service, **changes):
    before, changes = service.options(), given(changes)
    if 'country' in changes:
        service.previous.changing(service_countries.clean(changes['country']))
        service_countries.moved(service, service_countries.clean(changes['country']))
    service.save_options(changes)
    tell(service, before)


def tell(service, before):
    """A search looks for something else now. What may be open does not depend on this, see `service_promise`."""
    now, auto = service.options(), service.auto
    # A search that has yet to begin takes everything. One that runs has to hear at once that the consent is gone.
    names = now if auto.hoping else (*KEPT, 'allow_public', 'use_tor', 'use_warp', 'checked_only') if auto.running else KEPT
    if wishes := {name: now[name] for name in names if now[name] != before[name]}:
        service.loop.submit(service.auto.change(**wishes))
    if before['allow_public'] and not now['allow_public']:
        service.jobs.cancel_all('countries_more')
        if service._lists is not None:
            service._lists._found.clear()
    if any(now[name] != before[name] for name in (
            'allow_public', 'avoid_countries', 'site_countries', 'checked_only', 'strict_network',
            'kill_switch', 'hide_address', 'shield', 'chain')):
        service.jobs.cancel_all('site_country')
    if any(now[name] != before[name] for name in ('kill_switch', 'hide_address', 'shield')) and service.promise.closed_wish():
        service.jobs.cancel_all('game_ping')
    if any(now[name] != before[name] for name in ('kill_switch', 'hide_address', 'strict_network', 'shield', 'chain', 'use_tor')):
        service.game.enforce_invite_protection()
    if any(now[name] != before[name] for name in ('avoid_countries', 'allow_public', 'checked_only', 'game_mode')):
        service.connection.look_again()         # Away from there, or back when nothing else has worked.
    if now['site_countries'] != before['site_countries'] or now['avoid_countries'] != before['avoid_countries']:
        service.connection.look()


@action('ai.services')
def ai_services(service):
    """The services that `must_open` and `sites.check` take by their id, `ai` for all, and what to say about them."""
    from proxy_workbench.proxies.checks import ai_services as ai
    return dict(all=ai.ALL, services=[dict(
        id=preset.preset_id, name=preset.access.name, site=preset.access.site, source=preset.access.outside_source,
        terms=preset.access.terms_ru and dict(ru=preset.access.terms_ru, en=preset.access.terms_en))
        for preset in ai.services()], notes=[dict(id=name, ru=ru, en=en) for name, (ru, en) in ai.NOTES.items()],
        opens=service.opens.view() if service else None)     # The page on the website asks without a service.


@action('stop')
def stop(service):
    service_ended.keep(service)
    if service.loop.soon(_stopped(service)) is None:
        return dict(stopping=True)


async def _stopped(service):
    with service._press_lock:
        service.returning, service.coming = None, False
        service._presses += 1
        service.promise.disconnect()            # The one word that gives the direct way back.
        service.connection.generation += 1
        service.connection.starting = False
    service.jobs.cancel_all('countries_more')
    service.jobs.cancel_all('site_country')
    if service._lists is not None:
        service._lists._found.clear()
    await service.auto.leave()
    await service.connection.stop()
    service.private.set(resume=None)        # Also when the application is being closed at the same moment.
    return True


@action('select', id=str)
def select(service, id):
    if id != 'auto':
        service.find(id)
        saved = next((entry.check for entry, public in service.entries() if public['id'] == id), None)
        if service.connection.session is not None and 'invalid' in (
                service.connection.health().get(id, {}).get('code'), saved and saved['code']):
            raise UnblockError('invalid_node')      # The core refused this key. The earlier choice stays.
    before = service.previous.before()
    service.connection.select(None if id == 'auto' else id)
    service.previous.changed(before, None if id == 'auto' else id)


@action('cancel', job=str)
def cancel(service, job):
    found = service.jobs.get(job)
    if found.action in ('auto.start', 'shield.other'):
        found.given_up = True                   # The press itself may still be on its way, see `Auto.work`.
        service.promise.take_back()             # Before this press nothing was connected, and so it is again.
    service.jobs.cancel(job)


@action('answer', job=str)
def job_answer(service, job):
    """The private part of a job that was started with `"async": true`: a confirmation, an invitation, a password."""
    return answer(service.jobs.get(job))


@job('recover', keep=(bool, False))
async def recover(service, job, keep):
    """Give the system settings back, when the automatic attempt did not manage.

    Settings that somebody else has changed stay as they are, and the next start works again.
    If our own address is still in use there, that takes `keep`: the person sees to it.
    """
    try:
        return dict(state=await service.give_back(confirmed=True, keep=keep))
    finally:
        await service.close_ports()


# Why a site does not open -----------------------------------------------------

@job('diagnose', host=str, country=(str, None), agree=(bool, False))
async def diagnose(service, job, host, country, agree):
    """`country` is a two-letter code. Without it only the Russian list of approved sites is tried.

    The site is asked past the server, so it sees the address of the person: see `service_truth.ask_first`.
    """
    from ..diagnosis import diagnose as module, trust
    from .sites import typed
    host = typed(host)
    service_truth.ask_first(service, agree)
    report = await module.diagnose(host, country=country)
    service.found(report)
    server = service.private.get('server')
    advice = module.advise(report, has_nodes=bool(service.usable(True)), has_own_server=bool(server),
                           has_domain=bool(server and server.get('domain')))
    shown = trust.desktop_report(report, advice)
    if _no_such_name(report):
        shown.update(code='dns_not_found', confidence='high', advice=[])
    return shown


def _no_such_name(report):
    """Both the resolver of the system and an independent encrypted one say that the name does not exist.

    One of them alone proves nothing: a blocked name also disappears from the system resolver.
    """
    system, other = ({item.outcome for item in report.evidence if item.probe == probe}
                     for probe in ('system_dns', 'doh'))
    return (report.code == 'unknown' and bool(system) and system <= {'not_found', 'no_data'}
            and 'nxdomain' in other and 'ok' not in other)


@job('whitelist.check', country=(str, None))
async def whitelist_check(service, job, country):
    from ..diagnosis import diagnose as module
    report = await module.whitelist(country=country)
    if report.active is None:
        # Nothing answered at all, or too little to say either way. "No list here" would be a guess, and so
        # would "offline" in a country whose approved sites are not known: nobody has asked them.
        unclear = report.names or report.addresses or country is None or not module.approved(country)
        raise UnblockError('whitelist_unclear' if unclear else 'offline')
    service.found(report)
    return report.public()


# Without a server -------------------------------------------------------------

def _strategy(value):
    from ..ways.desync import DEFAULTS, Strategy
    if type(value) is str:
        found = next((item for item in DEFAULTS if item.name == value), None)
        if found is None:
            raise UnblockError('invalid_strategy')
        return found
    return Strategy.from_dict(value)


@job('desync.find', host=str, agree=(bool, False))
async def desync_find(service, job, host, agree):
    from ..ways import desync
    from .sites import typed
    host = typed(host)
    service_truth.ask_first(service, agree)
    result = await desync.find(host)
    if result.strategy is not None:
        service.keep_strategy(result.strategy)
    from ..diagnosis.field_report import desync_method
    for trial in result.trials:
        # A failure counts for a report only if it looks like the network, not like the site or this computer.
        method = trial.strategy and desync_method(trial.strategy)
        if method and (trial.ok or trial.code in ('timeout', 'reset', 'closed', 'truncated')):
            service.tried(method, trial.ok, latency=trial.ms or None, target=host)
    return dict(code=result.code, strategy=result.strategy and result.strategy.name, trials=[dict(
        strategy=trial.strategy and trial.strategy.name, ok=trial.ok, code=trial.code, ms=trial.ms)
        for trial in result.trials])


@action('desync.start', strategy=(str, None), agree=(bool, False))
def desync_start(service, strategy, agree):
    from ..ways import desync
    chosen = _strategy(strategy) if strategy else service.strategy()
    service_truth.ask_first(service, agree)     # Whatever uses this port goes past the server.

    async def run():
        running = service.tools.get('desync')
        if running is not None:
            running.proxy.use(chosen)
            running.agreed = agree
            return running.proxy.port
        proxy = desync.Proxy(chosen)
        port = await proxy.start()
        tool = Tool(lambda: dict(port=proxy.port, strategy=proxy.state()['strategy'].get('name')), proxy.close)
        tool.proxy, tool.agreed = proxy, agree
        await service.hold('desync', tool)
        _telegram_way(service)
        return port
    port = service.loop.run(run())
    service.keep_strategy(chosen)
    return dict(port=port, strategy=chosen.name)


@action('desync.stop')
def desync_stop(service):
    async def run():
        await service.drop('desync')
        _telegram_way(service)
        return True
    service.loop.soon(run(), 5)


def _bypass(service):
    """The port of a running DPI bypass, started by itself or together with the connection."""
    tool, helper = service.tools.get('desync'), service.connection._helper
    return tool.proxy.port if tool is not None else helper[1] if helper is not None else None


def _telegram_way(service):
    """Send the web entry of Telegram through the bypass while one runs. Asked again for each connection."""
    from ..ways import telegram_ws

    async def connect(host, port):
        bypass = _bypass(service)
        way = telegram_ws.through_socks(f'socks5://127.0.0.1:{bypass}') if bypass else telegram_ws._open
        return await way(host, port)

    running = service.tools.get('telegram')
    if running is not None:
        running.bypass = _bypass(service)
        running.proxy.connect = connect         # The routes that failed on the other way are tried again.
    return connect


def _telegram_follow(service):
    """Once a second: the bypass of the connection starts and ends without an action of its own."""
    running = service.tools.get('telegram')
    if running is not None and running.bypass != _bypass(service):
        async def renew():
            _telegram_way(service)
        service.loop.run(renew())


@action('telegram.start', agree=(bool, False))
def telegram_start(service, agree):
    """The reply holds the link with the proxy secret, because the person asked for it."""
    from ..ways import telegram_ws
    service_truth.ask_first(service, agree)     # Telegram sees the address of the person on this way.

    async def run():
        running = service.tools.get('telegram')
        if running is None:
            view = service.connection.view()
            upstream = f'socks5://127.0.0.1:{view["port"]}' if view['phase'] == 'connected' else None
            proxy = telegram_ws.TelegramProxy(service.folder, connect=_telegram_way(service), upstream=upstream)
            await proxy.start()
            running = Tool(lambda: dict(port=proxy.port), proxy.close, refresh=lambda: _telegram_follow(service))
            running.proxy, running.bypass = proxy, _bypass(service)
            await service.hold('telegram', running)
        running.agreed = agree
        return dict(link=running.proxy.link(), socks_link=running.proxy.socks_link(), port=running.proxy.port)
    return service.loop.run(run())


stopper('telegram')


@action('public.risks')
def public_risks(service):
    from ..nodes import public_nodes
    return dict(risks=public_nodes.warning(), sources=[item.public() for item in public_nodes.catalog()])


@job('public.collect', consent=(bool, False), restore=(bool, False))
async def public_collect(service, job, consent, restore):
    """Servers the person removed stay away, and `removed` tells how many. `restore` brings them back."""
    from proxy_workbench.delivery import fallback_sources
    from ..nodes import opens as opens_mod, public_nodes
    agreed(consent)
    away = frozenset() if restore else await blocking(service_countries._banned_keys, service)
    if restore:
        service.private.forget('banned')
    with (opens_mod.with_opens(service.opens),
          public_nodes.with_fallback(fallback_sources.list_backup_roots(service.data))):
        found = await public_nodes.collect(service.fetch(partial=True), consent=True, exclude=away)
    fallback_sources.record_collected_lists(service.data, found.reports)
    # A list that did not answer today must not take away its servers from yesterday.
    saved = await blocking(service.store.save_public, found.nodes, replace=found.complete, restore=restore)
    removed = found.removed + await blocking(service.store.removed, found.nodes)    # Also during the download.
    service.connection.renew()
    return dict(found.public(), nodes=saved, removed=removed)
