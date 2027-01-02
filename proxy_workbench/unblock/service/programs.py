"""Actions that run programs of the person: Tor, WARP keys, TURN, DNS tunnels, Psiphon and Snowflake."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from fnmatch import fnmatch
from functools import partial
import os
from pathlib import Path
import subprocess
import sys
import threading

from proxy_workbench.base.i18n import tr
from proxy_workbench.base.held import BRIEF, patiently
from . import ways as service_ways
from ..nodes.model import MAX_NAME, UnblockError
from .jobs import action, blocking, code_of, job
from .tools import Tool, agreed, given, local_path, programs, stopper, through


# Tor --------------------------------------------------------------------------

@action('tor.start', country=(str, None), bridges=(str, None), path=(str, None), approve=(bool, False))
def tor_start(service, country, bridges, path, approve):
    """Start Tor, the one of the person or the component. The progress is in the state, and the ready client joins the
    list of nodes.

    `bridges` are lines, `saved` for those of `tor.bridges`, or `auto`: then each kind of bridge that may work here
    has its turn. After an update of the person's Tor the event is `tor_changed`: with `approve` the new files are
    accepted.
    """
    from ..ways import tor, tor_bridges, tor_way
    if 'tor' in service.tools:
        raise UnblockError('already_running')
    auto = bridges == 'auto'
    if bridges == 'saved':
        bridges = '\n'.join(service.private.get('bridges', ()))
    lines = tor_bridges.parse_many(bridges) if bridges and bridges.strip() and not auto else ()
    if path is None and not tor.find() and not service.private.get('tor') and not service.tor_available():
        raise UnblockError('tor_missing')
    holder, cancel = dict(client=None, climb=None, view=dict(progress=0, status='starting')), threading.Event()

    def refresh():
        if (source := holder['client'] or holder['climb']) is not None:
            found = source.state()
            holder['view'] = {key: found[key] for key in ('status', 'progress', 'reason', 'warnings', 'version')
                              if key in found}

    async def close():
        cancel.set()                        # The first check of a program may take minutes.
        task.cancel()
        if holder['climb'] is not None:
            await blocking(holder['climb'].close)

    async def run():
        climb = None
        try:
            found = await blocking(service_ways.installation, service, path and str(local_path(path)), approve, cancel,
                                   auto)
            rounds = service_ways.tor_rounds(service, found) if auto else (
                tor_way.grouped(lines) or [(tor_bridges.VANILLA, ())])

            def make(some):
                return tor.Tor(found, service.folder / 'tor', some, [country.lower()] if country else ())
            # Whoever has chosen the bridges knows them, and may wait longer for them.
            stall = None if auto else dict.fromkeys((tor_bridges.VANILLA, *tor_bridges.TRANSPORTS), 90.0)
            climb = holder['climb'] = tor_way.Climb(make, rounds, stall=stall)
            client = await blocking(climb.run)
            holder['client'] = client
            await blocking(refresh)
            tool.node = client.to_node()
            service.tried('tor_' + climb.transport, True)
            if auto:
                service.passing.note(tor=climb.transport)
            service.event('tor_ready')
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            code, reason = code_of(exc, 'tor.start')
            if code == 'tor_bootstrap_timeout' and climb is not None and climb.transport:
                service.tried('tor_' + climb.transport, False)     # The program works, the network does not let it out.
            holder['code'] = code
            service.event(code if code.startswith('tor') else 'tor_failed', reason=reason or code)
            if service.tools.get('tor') is tool:
                del service.tools['tor']
            if climb is not None:
                await blocking(climb.close)

    async def begin():
        nonlocal task
        await service.hold('tor', tool)
        if {'homepc', 'door', 'visit'} & set(service.tools):
            from ..sharing import homepc as service_homepc
            await blocking(service_homepc.enforce_protection, service)
        task = asyncio.ensure_future(run())

    task, tool = None, Tool(lambda: holder['view'], close, refresh=refresh,
                            apart=lambda: programs(*holder['client'].programs))
    tool.holder = holder
    service.loop.run(begin())


stopper('tor')


@job('tor.identity')
async def tor_identity(service, job):
    """Other circuits, usually with another exit address."""
    tool = service.tools.get('tor')
    if tool is None or tool.node is None:
        raise UnblockError('tor_not_running')
    await blocking(tool.holder['client'].new_identity, wait=True)


@job('tor.install', key='tor.install')
async def tor_install(service, job):
    """Download Tor and ask for its bridges in advance. Nothing connects to Tor."""
    await service_ways.get_tor(service, job.progress)
    return dict(available=service.tor_available())


@job('tor.bridges', country=(str, None))
async def tor_bridges_find(service, job, country):
    """Ask the Tor Project for bridges. They stay private and are used by `tor.start` with `"bridges": "saved"`.

    Its address is often blocked as well. Then the request goes the way Tor Browser uses, through a
    large content network, with the transport program of the installed Tor.
    """
    proxy, cancel, tools = through(service), threading.Event(), None
    try:
        try:                                    # Without any Tor the bridges can still be asked for.
            tools = await blocking(service_ways.installation, service, None, False, cancel)
        except UnblockError as exc:
            if exc.code == 'cancelled':
                raise
        try:
            advice = await blocking(service_ways.ask_bridges, service, country, proxy, cancel, always=True, tools=tools)
        except UnblockError as exc:
            if exc.code != 'moat_unavailable':
                raise
            try:
                advice = await blocking(service_ways.ask_bridges, service, country, None, cancel, front=True, always=True,
                                        tools=tools)
            except UnblockError as other:       # Without a program for the front the first reason stays the reason.
                raise (exc if other.code.startswith('tor') else other) from None
    except asyncio.CancelledError:
        cancel.set()
        raise
    if not advice.bridges:
        raise UnblockError('no_bridges')
    service.private.set(bridges=[bridge.line for bridge in advice.bridges])
    return dict(count=len(advice.bridges), transports=sorted({bridge.transport for bridge in advice.bridges}))


# Cloudflare WARP ---------------------------------------------------------------

@job('warp.register', accept_terms=(bool, False))
async def warp_register(service, job, accept_terms):
    from dataclasses import replace
    from ..ways import warp
    from . import shield as service_shield
    agreed(accept_terms, 'terms_required')
    path = service.folder / 'warp.json'
    account = await blocking(warp.load, path)
    strict = service.promise.hidden_wish()
    if account is None:
        proxy = service_ways._server_proxy(service)
        if strict and proxy is None:
            account = await service_shield.register_through_any(service, job.stopped)
            return dict(**account.public())
        account = await warp.register(partial(warp.http_fetch, proxy=proxy), accept_terms=True)
        account = replace(account, via_server=bool(proxy))
        await blocking(warp.save, account, path)
    if strict:
        return dict(**account.public())
    current = (service.connection.view()['current'] or {}).get('id')
    if any(public['id'] == current and entry.node.options.get('private-key') == account.private_key
           for entry, public in service.entries()):
        raise UnblockError('already_running')       # A probe with the same account would take its traffic away.
    # Networks that know WARP often drop the plain handshake and let the disguised one pass.
    for shape in (None, True):
        try:
            endpoint = await warp.find_endpoint(account, amnezia=shape, progress=lambda tried, _: job.progress(tried))
            break
        except UnblockError as exc:
            if exc.code != 'warp_no_endpoint' or shape:
                raise
    ids = await blocking(service.save_nodes, [warp.node(account, endpoint, amnezia=shape)])
    return dict(id=ids[0], disguised=bool(shape), **account.public())


@job('warp.reregister', key='warp', accept_terms=(bool, False))
async def warp_reregister(service, job, accept_terms):
    """Replace the WARP registration strictly through a server, never directly."""
    from dataclasses import replace
    from ..ways import warp
    from . import shield as service_shield
    agreed(accept_terms, 'terms_required')
    paths = warp.account_paths(service.folder)
    path = paths[0]
    async with service.registering:
        old = await blocking(warp.load, path)
        extra = await blocking(warp.load, paths[1])
        proxy = service_ways._server_proxy(service)
        if proxy is not None and service.connection.settings.get('only') != service_shield.SEALED:
            fetch = partial(warp.http_fetch, proxy=proxy, timeout=10.0)
            if old is not None:
                await warp.remove(old, fetch=fetch)
            if extra is not None:
                await warp.remove(extra, fetch=fetch)
            account = await warp.register(fetch, accept_terms=True)
            account = replace(account, via_server=True)
            await blocking(warp.save, account, path)
        else:
            account = await service_shield.register_through_any(service, job.stopped, remove_old=old)
            if extra is not None and proxy is not None:
                with suppress(UnblockError):
                    await warp.remove(extra, fetch=partial(warp.http_fetch, proxy=proxy, timeout=10.0))
        patiently(lambda: paths[1].unlink(missing_ok=True), BRIEF)
    if service._shield is not None:
        service._shield._warp_cache = (None, None)
    if service.auto.way == service_shield.SEALED:
        service.shield.invalidate()
        service.auto.lost()
    return dict(**account.public())


@job('warp.forget')
async def warp_forget(service, job):
    """Delete the registration at Cloudflare and the account files. Their keys stop working."""
    from ..ways import warp
    accounts = await blocking(warp.load_accounts, service.folder)
    if not accounts:
        raise UnblockError('not_found')
    proxy = service_ways._server_proxy(service)
    # Cloudflare has never seen the address of an account that was made through a server. It must not see it at the end.
    if proxy is None and (service.promise.hidden_wish() or any(account.via_server for _, account in accounts)):
        raise UnblockError('shows_address')
    fetch = partial(warp.http_fetch, proxy=proxy, timeout=10.0) if proxy else None
    for _, account in accounts:
        await warp.remove(account, fetch=fetch)
    await blocking(warp.delete_accounts, service.folder)
    if service._shield is not None:
        service._shield._warp_cache = (None, None)


# Tunnels and programs of the person -------------------------------------------

#: File names under which these programs are published or built.
_NAMES = dict(psiphon=('psiphon-tunnel-core*', 'consoleclient*'), tunnel=('dnstt-client*',),
              volunteer=('snowflake-proxy*',))


def _titles():
    return dict(
        direct=tr('Выберите программу', 'Choose a program'),
        psiphon=tr('Выберите программу Psiphon', 'Choose the Psiphon program'),
        psiphon_config=tr('Выберите файл настроек Psiphon', 'Choose the Psiphon configuration file'),
        tunnel=tr('Выберите программу dnstt-client', 'Choose the dnstt-client program'),
        volunteer=tr('Выберите программу snowflake-proxy', 'Choose the snowflake-proxy program'))


def _installed(patterns):
    """Programs in the folders where they get installed. Downloads is left out: macOS asks a person about it."""
    home = Path.home()
    places = [*os.get_exec_path(), '/opt/homebrew/bin', '/usr/local/bin', home / 'go' / 'bin', home / 'bin',
              home / '.local' / 'bin']
    found = {}
    for place in map(Path, places):
        try:
            rows = sorted(place.iterdir()) if place.is_absolute() else ()
            for path in rows:
                name = path.name.lower()
                if any(fnmatch(name, pattern) for pattern in patterns) and path.is_file() and (
                        name.endswith('.exe') if os.name == 'nt' else os.access(path, os.X_OK)):
                    found.setdefault(path.resolve(), str(path))
        except OSError:
            continue
    return list(found.values())[:20]


@job('programs.find', key='programs', program=str)
async def programs_find(service, job, program):
    if program not in _NAMES:
        raise UnblockError('invalid_request')
    return dict(found=await blocking(_installed, _NAMES[program]))


@job('programs.choose', key='dialog', program=str)
async def programs_choose(service, job, program):
    """The file dialog of the system. Nothing is read or started, the answer is only a path."""
    if program not in _titles():
        raise UnblockError('invalid_request')
    return dict(path=await blocking(_choose, _titles()[program], job.stopped))


@action('programs.forget', program=str)
def programs_forget(service, program):
    if program not in _NAMES:
        raise UnblockError('invalid_request')
    service.private.merge('programs', **{program: None})
    if program == 'tunnel':
        service.private.set(tunnel=None)


_MAC = """on run argv
    try
        activate
    end try
    return POSIX path of (choose file with prompt (item 1 of argv))
end run"""
_WINDOWS = ('[Console]::OutputEncoding = [Text.Encoding]::UTF8; Add-Type -AssemblyName System.Windows.Forms; '
            '$owner = New-Object System.Windows.Forms.Form -Property @{TopMost = $true}; '
            '$dialog = New-Object System.Windows.Forms.OpenFileDialog; $dialog.Title = $env:WORKBENCH_TITLE; '
            "if ($dialog.ShowDialog($owner) -eq 'OK') { [Console]::Out.Write($dialog.FileName) }")


def _dialog(title):
    """The command of the file dialog and its environment, or None. No text becomes a part of a script."""
    if sys.platform == 'darwin':
        return ['/usr/bin/osascript', '-e', _MAC, title], None
    if sys.platform == 'win32':
        shell = Path(os.environ.get('SystemRoot', r'C:\Windows'), 'System32/WindowsPowerShell/v1.0/powershell.exe')
        return [str(shell), '-NoProfile', '-NonInteractive', '-STA', '-Command', _WINDOWS], dict(
            os.environ, WORKBENCH_TITLE=title)
    if os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'):
        for command in (['/usr/bin/zenity', '--file-selection', '--title=' + title],
                        ['/usr/bin/kdialog', '--title', title, '--getopenfilename', str(Path.home())]):
            if os.path.exists(command[0]):
                return command, None
    return None, None


def _choose(title, stopped):
    command, environment = _dialog(title)
    if command is None:
        raise UnblockError('file_dialog_unavailable')
    try:
        process = subprocess.Popen(command, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except OSError:
        raise UnblockError('file_dialog_unavailable') from None
    with process:
        while True:
            try:
                raw, _ = process.communicate(timeout=.3)
                break
            except subprocess.TimeoutExpired:
                if stopped():
                    process.kill()
    path = raw.decode('utf-8', 'surrogateescape').strip('\r\n')
    if stopped() or not path:
        raise UnblockError('cancelled')
    return path


async def _approval(service, name, path, sha256, measure):
    """(checksum, whether the person has agreed to it). A changed program is asked about again."""
    if sha256 is not None:
        return sha256.lower(), True
    found, saved = await blocking(measure, path), service.private.get('programs', {}).get(name, {})
    return found, saved.get('path') == str(path) and saved.get('sha256') == found


def _saved(service, name, program):
    """The program of this start: the one that was named or the one of the last time."""
    program = program or service.private.get('programs', {}).get(name, {}).get('path')
    if not program:
        raise UnblockError('binary_missing')
    return local_path(program)

@job('turn.start', key='turn', id=str, url=str, username=(str, ''), password=(str, ''), secret=(str, ''),
     streams=(int, 1), fingerprint=(str, None))
async def turn_start(service, job, id, url, username, password, secret, streams, fingerprint):
    """Carry the UDP of an own node through an own TURN server. The derived node joins the list."""
    from ..ways import turn_relay
    options = dict(secret=secret, streams=streams, fingerprint=fingerprint)
    relay = turn_relay.Relay(turn_relay.Settings.from_url(url, username, password, **options))
    node = (await relay.attach(service.find(id))).replace(name=f'{service.find(id).name} · TURN'[:MAX_NAME])
    await service.hold('turn', Tool(relay.state, relay.close, node=node, way='turn',
                                    apart=lambda: dict(bypass_addresses=relay.state()['bypass'])))
    return dict(id=node.key[:16])


stopper('turn')


@job('tunnel.resolvers', key='tunnel', domain=str)
async def tunnel_resolvers(service, job, domain):
    """Resolvers that answer here. `address` with its port and path is what `tunnel.start` takes."""
    from ..ways import dns_tunnel
    return dict(resolvers=[dict(item.public(), address=item.resolver.address)
                           for item in await dns_tunnel.probe_resolvers(domain)])


@job('tunnel.start', key='tunnel', domain=(str, None), public_key=(str, None), resolver=(str, None),
     transport=(str, None), kind=(str, None), program=(str, None), sha256=(str, None), id=(str, None))
async def tunnel_start(service, job, program, sha256, **wanted):
    """TCP inside DNS through the person's own dnstt client. An unknown program is first shown by its SHA-256.

    What is left out comes from the last start of the same tunnel.
    """
    from ..ways import dns_tunnel
    path, wanted, last = _saved(service, 'tunnel', program), given(wanted), service.private.get('tunnel', {})
    if wanted.get('domain') in (None, last.get('domain')):
        if 'kind' in wanted:                    # An ordinary SOCKS server behind the tunnel has no number.
            last = {name: value for name, value in last.items() if name != 'id'}
        wanted = {**last, **wanted}
    if not {'domain', 'public_key', 'resolver', 'transport'} <= wanted.keys():
        raise UnblockError('invalid_request')
    sha256, agreed_to = await _approval(service, 'tunnel', path, sha256, dns_tunnel.binary_sha256)
    if not agreed_to:
        return dict(started=False, sha256=sha256)
    ident = wanted.get('id')
    settings = dns_tunnel.Settings(wanted['domain'], wanted['public_key'], wanted['resolver'], wanted['transport'],
                                   wanted.get('kind', 'socks'), str(path), sha256,
                                   upstream=service.find(ident) if ident else None)
    tunnel = dns_tunnel.Tunnel(settings)
    port = await tunnel.start()
    node = dns_tunnel.to_node(port, settings, 'DNS tunnel')
    # A virtual network card answers plain questions for names itself, so such a tunnel ends there.
    apart = partial(programs, path) if settings.transport != 'udp' else None
    await service.hold('tunnel', Tool(tunnel.state, tunnel.close, node=node, way='dns_tunnel', apart=apart))
    service.private.set(tunnel=wanted)
    service.private.merge('programs', tunnel=dict(path=str(path), sha256=sha256))
    return dict(started=True, id=node.key[:16])


stopper('tunnel')


@action('tunnel.server_plan', domain=str, address=str, kind=(str, 'ssh'))
def tunnel_server_plan(service, domain, address, kind):
    """Records, commands and files for the other end, as text. Nothing is run."""
    from ..ways import dns_tunnel
    return dict(text=dns_tunnel.server_plan(domain, address, target_kind=kind).text())


@job('psiphon.start', key='psiphon', program=(str, None), config=(str, None), sha256=(str, None), region=(str, None))
async def psiphon_start(service, job, program, config, sha256, region):
    """Psiphon through the person's own console client and configuration file, or those of the last start."""
    from ..ways import psiphon
    path = _saved(service, 'psiphon', program)
    config = config or service.private.get('programs', {}).get('psiphon', {}).get('config')
    if not config:
        raise UnblockError('psiphon_config_invalid')
    sha256, agreed_to = await _approval(service, 'psiphon', path, sha256, psiphon.fingerprint)
    if not agreed_to:
        return dict(started=False, sha256=sha256)
    config = local_path(config)
    client = psiphon.Client(path, sha256, config, service.folder / 'psiphon', region=region, upstream=through(service))
    await client.start()
    node = client.to_node()
    await service.hold('psiphon', Tool(client.status, client.stop, node=node, apart=partial(programs, path)))
    service.private.merge('programs', psiphon=dict(path=str(path), sha256=sha256, config=str(config)))
    return dict(started=True, id=node.key[:16])


stopper('psiphon')


@job('volunteer.preview', wait=True, key='volunteer', program=(str, None), capacity=(int, 5), hours=(str, None),
     daily_mb=(int, None), on_battery=(bool, False), on_metered=(bool, False))
async def volunteer_preview(service, job, program, **settings):
    """Help strangers behind censorship reach Tor: what a Snowflake bridge will do on this computer."""
    from ..ways.volunteer import Settings
    bridge = service.volunteer()
    if program is not None:
        await blocking(bridge.connect, local_path(program))
        service.private.merge('programs', volunteer=dict(path=str(local_path(program))))
    shown = await blocking(bridge.preview, Settings(**settings))
    job.answer = dict(confirm=service.confirm.issue('volunteer', shown.pop('confirm')))
    return shown


@action('volunteer.saved')
def volunteer_saved(service):
    """What the form of `volunteer.preview` was filled with the last time, or nothing."""
    known = (service.folder / 'volunteer.json').exists()
    return dict(settings=service.volunteer().state()['settings'] if known else None)


@job('volunteer.start', key='volunteer', confirm=(str, None))
async def volunteer_start(service, job, confirm):
    bridge = service.volunteer()
    await blocking(bridge.enable, service.confirm.take('volunteer', confirm))
    await service.hold('volunteer', bridge_tool(bridge))


def bridge_tool(bridge):
    async def close():
        await blocking(bridge.close)
    return Tool(bridge.state, close)


@job('volunteer.stop', key='volunteer')
async def volunteer_stop(service, job):
    """Withdraw the consent: the bridge does not come back with the next start of the application."""
    await blocking(service.volunteer().disable)
    await service.drop('volunteer')
