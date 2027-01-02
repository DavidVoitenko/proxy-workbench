"""Actions of "Remove everything from this computer": four steps back, and then the application's own data.

A step is done only when a second look says so: the reply of a function that has worked is not a proof. The
interface shows a tick for `done` and nothing else, `waiting` is a thing that only the person can do, and
`failed` carries the reason. The command line and the uninstaller of Windows use the same steps.

Deleting the data comes last and by a separate wish. The passwords in the store of the system go while the
application still knows their names, the folders after it has ended, see `removal`.
"""
from __future__ import annotations

from contextlib import closing, suppress
import os
from pathlib import Path
import shlex
import sqlite3
import sys
import threading

from proxy_workbench.desktop import removal
from ..nodes.model import UnblockError
from .jobs import blocking, code_of, job
from .tools import agreed


#: In the order that protects the person: first the internet works without us, then the rest.
STEPS = ('connection', 'sharing', 'dns', 'login')
#: Shown only to a person who has let the application write its address into the settings of git, pip or npm.
DEVELOPER = 'developer'
#: Shown only while the lasting helper of the whole-computer mode is on this computer, see `stay`.
HELPER = 'helper'
_SHARING = ('sharing', 'homeexit', 'homepc', 'door', 'volunteer', 'page', 'feed', 'wifi', 'family', 'members')
_QUIT_AFTER = .8                    # the reply has to reach the page before the server stops


# How it is now ----------------------------------------------------------------

def _proxy_state(service):
    """`off` when the system goes past us, else the state of the switch. The journal is shared by the whole application."""
    from ..connection.runtime import SystemProxy
    status = SystemProxy(None, service.manager).status()
    return 'busy' if status['code'] == 'session_busy' else status['state']


def _connection_now(service):
    view, state = service.connection.view(), _proxy_state(service)
    if view['phase'] != 'stopped' or service.connection.starting or service.auto.active:
        return 'on', None
    if state != 'off' or service.marks.get('system_proxy'):
        return 'on', 'session_busy' if state == 'busy' else 'recovery_pending'
    return ('on', None) if set(service.tools) - {*_SHARING, 'dns'} else ('off', None)


def _open_gateway(service):
    """Whether the gateway of the found proxies is open to other devices of the network."""
    return getattr(getattr(service.application, 'gateway', None), 'lan', False) is True


def _invited(service):
    """The devices for the computer at home and for Minecraft that may still come in, or None. A list that cannot be
    read lets nobody in."""
    from proxy_workbench.vpn.exits import VpnError
    with suppress(VpnError):
        if (service.data / 'vpn-peers' / 'peers.json').exists() and (store := service.peers()).status()['enabled']:
            return store
    return None


def _sharing_now(service):
    if any(name in service.tools for name in _SHARING) or _open_gateway(service) or _invited(service) is not None:
        return 'on', None
    if (service.folder / 'volunteer.json').exists() and service.volunteer().state()['enabled']:
        return 'on', None
    if service.home_exit_wanted():
        return 'on', None
    # A mark without a running tool is a port that the router has not confirmed as closed.
    return ('on', 'port_map_failed') if any(map(service.marks.get, ('sharing', 'homeexit', 'door'))) else ('off', None)


def _dns_of_administrator():
    """Whether somebody has changed the DNS with `sudo`: that record is in a folder that only it can use."""
    from proxy_workbench.network.dns import system_apply as system_dns_apply
    own = system_dns_apply.default_dir()
    return os.name == 'posix' and own != system_dns_apply.admin_dir() and (
        system_dns_apply.admin_dir() / 'system-dns-recovery.json').exists()


def _dns_now(service):
    from .network import _dns_switch
    found = _dns_switch(service).status()
    if found['state'] == 'off' and 'dns' not in service.tools:
        return ('on', 'administrator_required') if _dns_of_administrator() else ('off', None)
    return ('waiting', 'profile') if found['state'] == 'waiting_for_user' and found.get('removing') else ('on', None)


def _host(service):
    """The desktop application around this service, see `service.Panel`. None in a terminal."""
    return getattr(getattr(service.application, '_unblock', None), 'host', None)


def _layout(service):
    host = _host(service)
    return host.layout if host is not None else removal.layout_of(service.data)


def _login(layout):
    from proxy_workbench.desktop.host import autostart_status
    return autostart_status(layout)


def _login_off(layout):
    from proxy_workbench.desktop.host import disable_autostart
    disable_autostart(layout)


def _links(layout, off=False):
    """The entries that open links of servers in this program. Without it a click on such a link would lead nowhere."""
    from proxy_workbench.desktop import link_handler
    if layout.portable:                         # It writes none, and those of an installed copy are not its own.
        return []
    return link_handler.left_over(layout) if off else link_handler.written(layout)


def _login_now(service):
    layout = _layout(service)
    if _links(layout):
        return 'on', None
    found = _login(layout)
    # The system can hold our item back, or its program is gone: it starts nothing, and the file is still ours.
    if (found.enabled or found.refused or found.supported and found.path is not None
            and not found.path.is_symlink() and found.path.is_file()):
        return 'on', None
    if not found.supported and not layout.portable and found.path is not None and found.path.exists():
        return 'on', 'login_other'              # Another copy of the application starts there.
    if not found.supported and not layout.portable and sys.platform == 'win32':
        return 'on', 'login_other'
    return 'off', None


def _orphan(path):
    """A login item of Linux whose program is gone, for example an AppImage that somebody has deleted or replaced.

    No other copy can take it out any more. A line with escapes is not judged: it could be read wrongly.
    """
    try:
        line = next(line for line in path.read_text('utf-8').splitlines() if line.startswith('Exec='))
        program = Path(shlex.split(line[5:])[0].replace('%%', '%'))
    except (OSError, UnicodeError, ValueError, IndexError, StopIteration):
        return False
    return '\\' not in line and program.is_absolute() and not program.exists()


def _developer_now(service=None):
    from proxy_workbench.integrations.dev.user_profile import MARKER
    return ('on', DEVELOPER) if os.name == 'posix' and os.path.lexists(Path.home() / MARKER) else ('off', None)


def _helper_now(service=None):
    """That of another account is his, and it stays."""
    from ..connection import elevated_helper
    if elevated_helper.busy():
        return 'on', 'device_busy'
    return ('off', None) if elevated_helper.state()['state'] in ('absent', 'other') else ('on', None)


def steps_of(service=None):
    """The steps that this person sees."""
    more = ((HELPER, _helper_now), (DEVELOPER, _developer_now))
    return (*STEPS, *(step for step, now in more if now(service)[0] != 'off'))


_NOW = dict(connection=_connection_now, sharing=_sharing_now, dns=_dns_now, login=_login_now, developer=_developer_now,
            helper=_helper_now)


# One step ---------------------------------------------------------------------

async def _connection(service):
    from .actions import _stopped
    await _stopped(service)
    for name in [name for name in service.tools if name not in (*_SHARING, 'dns')]:
        await service.drop(name)
    panel = getattr(service.application, 'system_proxy', None)
    if panel is not None and getattr(panel, 'stop', None) is not None and _proxy_state(service) != 'off':
        await blocking(panel.stop)              # The same setting, turned on by the page of the found proxies.
    if service.marks.get('system_proxy') or _proxy_state(service) == 'recovery':
        await service.give_back(confirmed=True)


async def _sharing(service):
    if (service.folder / 'volunteer.json').exists():
        await blocking(service.volunteer().disable)
    if service.home_exit_wanted():
        await blocking(service.home_exit().stop)
    for name in _SHARING:
        await service.drop(name)
    await blocking(service.game.close)
    if (store := await blocking(_invited, service)) is not None:
        await blocking(store.revoke_all)
    if _open_gateway(service):
        await blocking(service.application.toggle_gateway_lan, dict(enabled=False))
    await service.close_ports()


async def _dns(service):
    from .network import _dns_switch
    await service.drop('dns')
    switch = await blocking(_dns_switch, service)
    if (await blocking(switch.status))['state'] != 'off':
        await blocking(switch.restore, confirmed=True)
    service.dns_recovery = False


async def _login_step(service):
    layout = _layout(service)
    await blocking(_links, layout, True)
    found = _login(layout)
    if found.supported:
        await blocking(_login_off, layout)
    elif found.path is not None and _orphan(found.path):
        found.path.unlink()


async def _developer(service):
    """Take our lines out of the settings of git, pip and npm. A file that somebody has changed since stays as it is."""
    from proxy_workbench.integrations.dev.user_profile import manage
    await blocking(manage, 'restore', confirm=True, recover=True)


async def _helper(service):
    from ..connection import elevated_helper
    await blocking(elevated_helper.forget)


_DO = dict(connection=_connection, sharing=_sharing, dns=_dns, login=_login_step, developer=_developer, helper=_helper)


async def perform_step(service, step):
    """Do one step and look again. Returns `done`, `waiting` or `failed`, and `was`: whether there was anything to do."""
    from .stay import forgotten
    error, was = None, True
    if step == STEPS[0]:
        forgotten(service)                      # Nothing may bring a helper back that was sent away because of a fault.
    try:
        was = (await blocking(_NOW[step], service))[0] != 'off'
        if was:
            await _DO[step](service)
    except Exception as exc:
        error = code_of(exc, f'undo.{step}')
    try:
        state, code = await blocking(_NOW[step], service)
    except Exception as exc:
        state, (code, _) = 'on', code_of(exc, f'undo.{step}')
    result = 'done' if state == 'off' else 'waiting' if state == 'waiting' else 'failed'
    return dict(step=step, state=result, was=was,
                code=None if result == 'done' else code or (error[0] if error else 'restore_failed'))


@job('undo.step', wait=True, key='undo', step=str)
async def undo_step(service, job, step):
    if step not in _NOW:
        raise UnblockError('invalid_request')
    return await perform_step(service, step)


# The data ---------------------------------------------------------------------

def _references(service):
    """Names of the passwords that this data folder has put into the store of the system: `(service, account)`."""
    from proxy_workbench.base import paths, vault as os_vault
    from ..servers.cloud_ip import SERVICE
    found = [(SERVICE, provider) for provider in sorted(service.private.get('cloud_keys', {}))]
    vault_ref = os_vault.ProfileVault(service.data).keychain_reference()
    if vault_ref is not None:
        found.append(vault_ref)
    for name, owner in ((paths.PRIVATE_DB, 'proxy-workbench.personal'), ('proxies.sqlite3', 'proxy-workbench')):
        path = service.data / name
        if not path.is_file():
            continue
        with suppress(sqlite3.Error, ValueError), closing(
                sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True, timeout=3)) as conn:
            found += [(owner, f'access:{row[0]}') for row in conn.execute(
                'SELECT secret_ref FROM accesses WHERE secret_ref IS NOT NULL AND secret_ref<>""')]
    return list(dict.fromkeys(found))


def _keychain():
    from ..servers.cloud_ip import _keychain
    return _keychain()


def forget_passwords(service):
    """Delete them and look again. Returns `(deleted, left)`."""
    from proxy_workbench.base import vault as os_vault
    pv = os_vault.ProfileVault(service.data)
    vault_ref = pv.keychain_reference()
    v_deleted, v_left = pv.forget_key() if vault_ref is not None else (0, 0)
    names = [item for item in _references(service) if item != vault_ref]
    if not names:
        return v_deleted, v_left
    keychain = _keychain()
    if keychain is None:                        # They were kept for a session only, or the store is locked.
        return v_deleted, v_left + len(names)
    left = 0
    for owner, account in names:
        with suppress(Exception):               # A missing entry is an error for some stores.
            keychain.delete_password(owner, account)
        try:
            left += keychain.get_password(owner, account) is not None
        except Exception:
            left += 1
    return v_deleted + (len(names) - left), v_left + left


def _rented(service):
    """The host of a server that somebody pays for. The application cannot end that."""
    saved = service.private.get('server')
    return saved.get('host') if type(saved) is dict and type(saved.get('host')) is str else None


def _program():
    """How this copy came here, because every kind is removed in its own way."""
    from proxy_workbench.desktop import host as desktop
    if not desktop.frozen():
        return 'source'
    if sys.platform == 'darwin':
        return 'app'
    if sys.platform == 'win32':
        from pathlib import Path
        folder = Path(sys.executable).resolve().parent
        return 'installed' if any(folder.glob('unins*.exe')) else 'folder'
    return 'file'


def _waiting(service):
    """Records in the home folder that are still needed, because the step they belong to is not finished."""
    needed = []
    for step, name in (('connection', 'proxy'), ('dns', 'dns')):
        try:
            if _NOW[step](service)[0] != 'off':
                needed.append(name)
        except Exception:
            needed.append(name)
    return tuple(needed)


@job('undo.look', wait=True)
async def undo_look(service, job):
    """What of the application is on this computer now. Changes nothing and opens no password store."""
    def look():
        layout, steps = _layout(service), []
        for step in steps_of(service):
            try:
                state, code = _NOW[step](service)
            except Exception as exc:
                state, code = 'on', code_of(exc, f'undo.{step}')[0]
            steps.append(dict(step=step, state=state, code=code))
        shown = removal.plan(removal.places(layout))
        from proxy_workbench.base.vault import ProfileVault
        vault_locked = False
        try:
            servers = len([1 for entry in service.store.entries() if entry.node.source == 'personal'])
        except UnblockError as exc:
            if exc.code not in ('vault_locked', 'vault_key_lost'):
                raise
            servers = 0
            vault_locked = True
        return dict(steps=steps, servers=servers, vault_locked=vault_locked,
                    vault_key=ProfileVault(service.data).keychain_reference() is not None,
                    logs=str(layout.logs),
                    passwords=len(_references(service)), size=shown['size'], items=shown['items'][:100],
                    strange=shown['strange'] + removal.older(layout), system=sys.platform, program=_program(), portable=layout.portable,
                    rented=_rented(service), telegram='telegram' in service.tools)
    return await blocking(look)


@job('undo.erase', wait=True, key='undo', agree=(bool, False))
async def undo_erase(service, job, agree):
    """Delete the passwords now, and the folders as soon as the application has ended. This cannot be taken back.

    Without the internet settings given back nothing is deleted: afterwards nobody would know how they were.
    """
    agreed(agree, 'confirm_required')
    host = _host(service)
    if host is None:
        raise UnblockError('not_allowed')       # A terminal deletes by itself, see `cli`.
    if not removal.recognized(host.layout):
        raise UnblockError('invalid_path')
    steps = [await perform_step(service, step) for step in steps_of(service)]
    for row in steps:
        if row['step'] in ('connection', HELPER) and row['state'] != 'done':
            raise UnblockError(row['code'])
    from ..connection import elevated_helper
    if elevated_helper.busy():
        raise UnblockError('device_busy')
    if elevated_helper.state()['state'] not in ('absent', 'other'):
        raise UnblockError('helper_left')
    deleted, left = await blocking(forget_passwords, service)
    farewell = removal.Farewell(host.layout, waiting=await blocking(_waiting, service),
                                address=tuple(host.server.server_address[:2]))
    host.farewell = farewell
    timer = threading.Timer(_QUIT_AFTER, host.quit, kwargs=dict(reason='erase'))
    timer.daemon = True
    timer.start()
    job.answer = dict(receipt=f'/removed/{farewell.nonce}')
    return dict(passwords=deleted, passwords_left=left, 
                undone=[dict(step=row['step'], code=row['code']) for row in steps if row['state'] != 'done'])


__all__ = ['STEPS', 'forget_passwords', 'perform_step', 'steps_of']
