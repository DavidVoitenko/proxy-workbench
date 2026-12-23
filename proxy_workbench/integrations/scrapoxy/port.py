"""Checked accounts from an exact, owner-reviewed Scrapoxy import."""
from __future__ import annotations

import hmac
import re
import secrets
import time

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.vpn import personal as vpn_personal


def choices(group, rows, *, no_login=False):
    """Bind each line to this review and its latest confirmed HTTPS measurement."""
    if no_login and not group.reopened:
        return
    require_auth = not no_login
    now = time.time()
    for line, row in zip(group.matches, rows, strict=True):
        if row['auth'] is not require_auth:
            continue
        if row['over_limit'] or (row.get('history') or {}).get('quarantined') is not False:
            continue
        if group.run and (row['id'] not in group.initial or row['id'] in group.pending
                          or group.initial[row['id']][2] == row['checked_at']):
            continue
        country = vpn_personal.observed_country(row, now=now)
        if country:
            proof = group._tag('port', group.approval, line, country, row['checked_at'], row['auth'])
            yield dict(line=line, country=country, proof=proof.hex())


def _close(desk):
    try:
        desk._close_listener()
    finally:
        desk._save_file()


def handle(desk, body):
    """Called under the personal desk lock. Stopping is independent of preview expiry."""
    if body.get('confirm') is not True:
        raise personal.PersonalError('confirmation_required')
    if body['action'] == 'stop-group-port':
        key = body.get('binding')
        if (body.keys() != {'action', 'confirm', 'binding'} or type(key) is not str
                or not re.fullmatch('[a-f0-9]{32}', key)):
            raise personal.PersonalError('invalid_request')
        if not hmac.compare_digest(getattr(desk.listener, 'scrapoxy_binding', ''), key):
            raise personal.PersonalError('scrapoxy_stale')
        _close(desk)
        return dict(closed=True)

    port = body.get('port')
    multi = 'profiles' in body
    mode = body.keys() & {'remember', 'resume'}
    fields = {'line', 'country', 'proof'}
    # Password-free upstream access is opt-in per line on a reopened,
    # encrypted multi-client group. A missing secret is never an opt-in.
    consent = body.get('confirm_no_login', [])
    extra = body.keys() & {'confirm_no_login'}
    if extra and (not multi or type(consent) is not list or not 1 <= len(consent) <= 8
                  or any(type(line) is not int for line in consent) or len(set(consent)) != len(consent)):
        raise personal.PersonalError('invalid_request')
    requested = body.get('profiles') if multi else [{k: body.get(k) for k in fields}]
    if (mode and (not multi or len(mode) != 1)
            or body.keys() != {'action', 'confirm', 'port', 'batch'} | mode | extra | ({'profiles'} if multi else fields)
            or type(port) is not int or not 1024 <= port <= 65535
            or type(requested) is not list or multi and not 2 <= len(requested) <= 8
            or any(type(p) is not dict or p.keys() != fields or type(p['line']) is not int
                   or type(p['proof']) is not str or not re.fullmatch('[a-f0-9]{64}', p['proof'])
                   for p in requested)
            or len({p['line'] for p in requested}) != len(requested)):
        raise personal.PersonalError('invalid_request')
    if desk.listener is not None:
        raise personal.PersonalError('disconnect_first')
    if desk.running or desk.sync.busy:
        raise personal.PersonalError('busy')
    batch = desk.scrapoxy_batch
    if desk.closed or not batch or body['batch'] != batch.token or not batch.group or not batch.group.approval:
        raise personal.PersonalError('scrapoxy_stale')
    group = batch.group
    rows = group.rows(desk, batch)
    if multi:
        from . import saved as scrapoxy_saved
        if not group.reopened or batch.storage != 'file':
            raise personal.PersonalError('scrapoxy_stale')
        matches, slot, clients = scrapoxy_saved.read(desk)
        if matches != group.matches or any(body[key] != slot for key in mode):
            raise personal.PersonalError('scrapoxy_stale')
        if 'resume' in body:
            expected = dict(port=port, profiles=[dict(line=p['line'], country=p['country']) for p in requested])
            if clients != expected or scrapoxy_saved.recheck_pending(desk._db['file']):
                raise personal.PersonalError('scrapoxy_stale')
    eligible = {entry['line']: entry for entry in choices(group, rows)}
    if consent:
        eligible.update((entry['line'], entry) for entry in choices(group, rows, no_login=True))
    indexed = dict(zip(group.matches, rows, strict=True))
    selected = {}
    for entry in requested:
        match = eligible.get(entry['line'])
        if (not match or match['country'] != entry['country']
                or not hmac.compare_digest(match['proof'], entry['proof'])):
            raise personal.PersonalError('scrapoxy_stale')
        selected[entry['line']] = indexed[entry['line']]
    approved = frozenset(consent)
    if approved != {line for line, row in selected.items() if not row['auth']}:
        raise personal.PersonalError('confirmation_required')
    try:
        if multi:
            from .profiles import open_profiles
            open_profiles(desk, selected, port, no_login=approved)
        else:
            desk._open_listener(list(selected.values()), dict(confirm=True, hard_limit=True), port=port, protected=True)
    except OSError:
        raise personal.PersonalError('scrapoxy_port_busy') from None
    try:
        listener = desk.listener
        if (not listener.protected_binding or not listener.token or listener.token != listener.gateway.token
                or listener.gateway.allow_local_without_auth or listener.lan or not listener.thread.is_alive()
                or [s.getsockname() for s in listener.server.sockets] != [('127.0.0.1', port)]
                or time.monotonic() >= batch.deadline
                or any(vpn_personal.observed_country(row) != eligible[n]['country'] for n, row in selected.items())):
            raise personal.PersonalError('scrapoxy_stale')
        # Retire the raw export and the single-use review. Keep only the original
        # short-lived matching receipts, including their original deadline.
        if desk.ticket:
            desk._forget()
            desk.scrapoxy_batch = batch
        group.approval = None
        listener.scrapoxy_binding = secrets.token_hex(16)
        if multi:
            listener.check_profiles = {p['token']: p for p in group.profiles(desk)
                                       if p['spec'].get('exit_lookup') is True}
            if 'remember' in body:
                scrapoxy_saved.remember_clients(desk, port, selected)
            return dict(port=port, binding=listener.scrapoxy_binding, profiles=[
                dict(line=p.line, username=p.username, password=p.route.token)
                for p in listener.scrapoxy_members.values()])
        return dict(port=port, binding=listener.scrapoxy_binding, password=listener.token)
    except Exception:
        _close(desk)
        raise
