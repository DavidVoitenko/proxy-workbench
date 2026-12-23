"""Desktop owner controls for a short-lived personal CONNECT listener."""
from __future__ import annotations

from contextlib import suppress
import hashlib
import json
import math
import re
import secrets
import sys
import threading
import time
from types import SimpleNamespace

from proxy_workbench.base import local_files as corporate_bundle
from . import pac as corporate_pac, pac_policy as corporate_pac_policy
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.checks import engine as proxytool
from . import pac_kerberos as kerberos
from proxy_workbench.gateway import server as gateway
from .. import system_proxy_gateway
from proxy_workbench.vpn import distribution as vpn_distribution
from .pac_gateway import PACGrant
from proxy_workbench.integrations.proxybroker.serve import _fresh


def _stamp(path):
    path = corporate_bundle.local_path(path)
    directory = path.parent.lstat()
    vpn_distribution._safe(directory, directory=True)
    file = path.lstat()
    vpn_distribution._safe(file)
    return (directory.st_dev, directory.st_ino, file.st_dev, file.st_ino, file.st_mtime_ns, file.st_ctime_ns)


class _PinnedFile:
    """The CLI accepts an explicit local path. Desktop pins a private file instance."""
    stamp = None

    def revoke(self):
        super().revoke()
        self.stop.set()

    def _read(self):
        try:
            before = _stamp(self.path)
            if self.stamp is not None and before != self.stamp:
                raise ValueError
            raw = super()._read()
            if before != _stamp(self.path):
                raise ValueError
            self.stamp = before
            return raw
        except (ValueError, OSError):
            raise corporate_pac.CorporatePACError('pac_changed') from None


class _DesktopGrant(_PinnedFile, PACGrant):
    pass


class _KerberosGrant(_PinnedFile, kerberos.KerberosGrant):
    pass


def _windows():
    return sys.platform == 'win32'


class KerberosListener(gateway.Background):
    """Own a personal port without creating a stored account or vault entry."""

    storage = access_id = phone_binding = replay_binding = None
    phone_paused = False

    def _listen(self, data, *, bind, token, endpoint, guard):
        return kerberos.listen(data, endpoint, guard)

    @property
    def slots(self):
        return self.gateway.slots

    @property
    def revoked(self):
        return self.gateway._grant_guard.revoked

    def info(self):
        guard = self.gateway._grant_guard
        live = guard.active and not guard.revoked and not guard.stop.is_set() and guard.time_remaining() > 0
        return dict(id=None, url=f'http://127.0.0.1:{self.port}' if live else None,
                    password_required=True, pac_connect=True, provider_queue=self.slots.snapshot())

    def close(self):
        self.gateway._grant_guard.stop.set()
        self.slots.close()
        super().close()


def _account(item):
    return dict(id=item['id'], revision=item['revision'], proxy=item['proxy'])


def _eligible(item):
    if not _fresh(item):
        return False
    try:
        return corporate_pac_policy.approved_proxy(item['proxy']) == item['proxy']
    except ValueError:
        return False


def _guard(desk):
    guard = getattr(getattr(desk.listener, 'gateway', None), '_grant_guard', None)
    return guard if isinstance(guard, _PinnedFile) else None


def _finish(desk, guard):
    guard.stop.set()
    with desk.lock:
        if _guard(desk) is guard:
            if isinstance(guard, _KerberosGrant):
                desk._close_listener()
                return
            try:
                desk._close_listener()
            finally:
                desk._save_file()


def _watch(desk, guard, binding):
    # The listener itself enforces PAC and vault revocation during handshakes
    # and relays. Also check freshness, live policy and budgets as in the CLI.
    try:
        if isinstance(guard, _KerberosGrant):
            # The shared Windows gateway runs its own PAC and denylist monitor.
            guard.stop.wait(guard.time_remaining())
            return
        while not guard.stop.wait(min(1, guard.time_remaining())) and guard.time_remaining() > 0:
            binding.probe(binding.port)
    except Exception:
        pass
    finally:
        # A lost vault can also reject the final save. The desk already
        # discards that stale unlock and retains the durable reservation.
        with suppress(personal.PersonalError):
            _finish(desk, guard)


def _current(desk, guard):
    runner = desk.listener
    service = runner.gateway
    if isinstance(guard, _KerberosGrant) and (
            not runner.thread.is_alive() or not runner.server.is_serving() or service.shutting_down
            or service.require_mutual is not guard.require_mutual
            or not runner.token or runner.token != service.token or service.allow_local_without_auth
            or [sock.getsockname() for sock in runner.server.sockets] != [('127.0.0.1', runner.port)]):
        return False
    return (service.pool.route_policy is guard and service.endpoint.canonical == guard.proxy
            and guard.verify_sync(service.access, service.vault))


def _status(desk):
    guard = _guard(desk)
    if guard is not None and guard.active:
        try:
            if _current(desk, guard):
                mode = {}
                if isinstance(guard, _KerberosGrant):
                    service = desk.listener.gateway
                    account = dict(proxy=guard.proxy, spn='HTTP/' + service.endpoint.host)
                    mode['require_kerberos_mutual'] = service.require_mutual
                    if service.require_mutual:
                        verified, failed = service.mutual_counts
                        mode['mutual_checks'] = dict(verified=verified, failed=failed)
                else:
                    account = dict(id=guard.account, proxy=guard.proxy, revision=guard.revision)
                return dict(active=dict(listener=guard.binding, url=desk.listener.info()['url'],
                                        remaining=math.ceil(guard.time_remaining()), count=len(guard.hosts),
                                        direct_count=len(guard.direct), pac_sha256=guard.digest, account=account, **mode))
        except Exception:
            pass
        guard.stop.set()
        return dict(ended=True)
    if desk.listener is not None or desk.running or desk.sync.busy:
        return dict(occupied=True)
    return dict(accounts=[_account(row) for row in desk._items() if _eligible(row)], kerberos=_windows())


def _prepare(desk, body):
    start = body.get('action') == 'start'
    windows = 'approved_proxy' in body
    mutual = body.get('require_kerberos_mutual', False)
    fields = {'action', 'confirm_sha256', 'confirm_owned_host', 'seconds'}
    if windows:
        fields.update(('approved_proxy', 'confirm_kerberos_spn'))
        if 'require_kerberos_mutual' in body:
            fields.add('require_kerberos_mutual')
        if start:
            fields.update(('confirm_kerberos', 'pac_confirm_proxy_positions'))
    else:
        fields.update(('ids', 'expected_accesses'))
    if start:
        fields.update(('review', 'confirm', 'confirm_pac'))
    # A position is relative to the reviewed, ordered list of names. Sending
    # indices keeps even 64 full-length names within the Desktop request limit.
    direct_key = 'pac_confirm_direct_positions' if start else 'pac_direct_positions'
    if direct_key in body:
        fields.add(direct_key)
    positions = body.get(direct_key, [])
    pin = body.get('confirm_sha256')
    hosts = body.get('confirm_owned_host')
    if (body.get('action') not in ('preview', 'start') or set(body) != fields
            or type(mutual) is not bool
            or not windows and (type(body['ids']) is not list or len(body['ids']) != 1)
            or type(pin) is not str or not re.fullmatch('[a-fA-F0-9]{64}', pin)
            or type(hosts) is not list or not 1 <= len(hosts) <= 64
            or any(type(name) is not str or not 1 <= len(name) <= 253 for name in hosts)
            or len(set(hosts)) != len(hosts)
            or type(positions) is not list or len(positions) > len(hosts)
            or (direct_key in body and not positions)
            or any(type(i) is not int or not 1 <= i <= len(hosts) for i in positions)
            or positions != sorted(set(positions))
            or type(body['seconds']) is not int or not 1 <= body['seconds'] <= 900):
        raise personal.PersonalError('invalid_request')
    if desk.listener is not None or desk.running or desk.sync.busy:
        raise personal.PersonalError('busy')
    review = getattr(desk, '_pac_review', None)
    desk._pac_review = None
    data = desk.path.parent
    if windows:
        if not _windows():
            raise personal.PersonalError('windows_sspi_required')
        try:
            endpoint = kerberos.approved_endpoint(body['approved_proxy'], body['confirm_kerberos_spn'])
            data = kerberos.profile(data)
        except ValueError:
            raise personal.PersonalError('invalid_corporate_pac') from None
        account = dict(proxy=endpoint.canonical, spn=body['confirm_kerberos_spn'])
        if start:
            approved = body['pac_confirm_proxy_positions']
            if (body['confirm_kerberos'] is not True or type(approved) is not list
                    or any(type(i) is not int for i in approved)
                    or approved != [i for i in range(1, len(hosts) + 1) if i not in positions]):
                raise personal.PersonalError('confirmation_required')
        unlock = None
    else:
        item, = desk._selected(body)
        if not _eligible(item):
            raise personal.PersonalError('check_first')
        vault = desk._file
        vault.require_current(vault.unlock_id)
        account, unlock = _account(item), vault.unlock_id
    # An abandoned review must not keep the entered service names in the desk.
    inputs = (account, pin.lower(), hosts, positions, body['seconds'], mutual)
    identity = (unlock, hashlib.sha256(json.dumps(inputs).encode()).digest())
    if start and (body['confirm'] is not True or body['confirm_pac'] is not True
                  or not review or body['review'] != review[0] or identity != review[1]
                  or time.monotonic() >= review[2]):
        raise personal.PersonalError('confirmation_required')
    rules = proxytool.load_local_denylist(data)
    if rules.error or rules.invalid or rules.match(account['proxy']):
        raise personal.PersonalError('blocked')
    path = data / 'corporate-pac' / 'proxy.pac'
    args = SimpleNamespace(confirm_owned_host=hosts, seconds=body['seconds'],
                           confirm_direct_host=[hosts[i - 1] for i in positions])
    try:
        if windows:
            args.pac, args.confirm_sha256 = path, pin.lower()
            args.require_kerberos_mutual = mutual
            guard = _KerberosGrant(args, endpoint.canonical)
        else:
            args.pac, args.confirm_sha256, args.approved_proxy = [path], [pin.lower()], [item['proxy']]
            guard = _DesktopGrant(args, item, vault, threading.Event())
    except ValueError:
        raise personal.PersonalError('invalid_corporate_pac') from None
    if any(rules.match(f'https://{host}:443') for host in guard.direct):
        raise personal.PersonalError('blocked')
    guard.bind_rules(data, rules)
    plan = (guard.stamp, rules.digest, guard.rows)
    if not start:
        ticket = secrets.token_hex(16)
        desk._pac_review = (ticket, identity, time.monotonic() + 120, plan)
        reply = dict(review=ticket, account=account, rows=guard.rows, pac_sha256=guard.digest,
                     upstream_pinned=True, applied=False)
        if windows:
            reply['require_kerberos_mutual'] = guard.require_mutual
        return reply
    if plan != review[3] or time.monotonic() >= review[2]:
        raise personal.PersonalError('preview_expired')
    guard.binding = secrets.token_hex(16)
    return (endpoint if windows else item), guard


def action(desk, body):
    if type(body) is not dict:
        raise personal.PersonalError('invalid_request')
    guard = None
    try:
        with desk.lock:
            if desk.closed:
                raise personal.PersonalError('unavailable')
            if body == {'action': 'status'}:
                return _status(desk)
            if body.get('action') == 'stop':
                active = _guard(desk)
                if (not active or set(body) != {'action', 'listener', 'confirm'}
                        or body['confirm'] is not True or body['listener'] != active.binding):
                    raise personal.PersonalError('confirmation_required')
                _finish(desk, active)
                return dict(stopped=True)
            if body.get('action') in ('rotation-preview', 'rotation-apply'):
                from .pac_update import desktop_rotation
                return desktop_rotation(desk, body)
            desk._pac_rotation = None
            result = _prepare(desk, body)
            if body['action'] == 'preview':
                return result
            item, guard = result
            if isinstance(guard, _KerberosGrant):
                try:
                    desk.listener = KerberosListener(guard.path.parent.parent, host='127.0.0.1', port=0,
                                                     lan=False, endpoint=item, guard=guard)
                except corporate_pac.CorporatePACError as exc:
                    raise personal.PersonalError(exc.code) from None
                guard.active = True
                reply = _status(desk)
                if not reply.get('active', {}).get('url'):
                    raise personal.PersonalError('unavailable')
                threading.Thread(target=_watch, args=(desk, guard, None), name='personal-pac', daemon=True).start()
                # Only this response contains the local Basic key. The SSPI
                # output is confined to the proxy connection on the listener loop.
                return dict(reply, local_key=desk.listener.token)
            desk._open_listener([item], body, pac_guard=guard)
            binding = system_proxy_gateway._Selection(SimpleNamespace(personal=desk), True)

        # The heartbeat takes the desk lock on a worker. Withhold the address
        # and deny all CONNECT requests until this exact instance is ready.
        binding.probe(binding.port)
        with desk.lock:
            if _guard(desk) is not guard or not _current(desk, guard):
                raise personal.PersonalError('unavailable')
            guard.active = True
            threading.Thread(target=_watch, args=(desk, guard, binding), name='personal-pac', daemon=True).start()
            return _status(desk)
    except Exception:
        if guard is not None:
            _finish(desk, guard)
        raise
