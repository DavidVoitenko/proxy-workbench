"""Owner-only desktop workspace transfer. No arbitrary client-selected paths."""
from __future__ import annotations

import base64
import binascii
import hashlib
import os
import re
import secrets
import threading
import time

from . import export as workspace_export, plan as plans, plan_store as store, upgrade as workspace_upgrade


_FIELDS = {
    'plan': {'action', 'format', 'content', 'name'},
    'apply': {'action', 'format', 'content', 'name', 'confirm', 'ticket', 'plan_id', 'approve_policy'},
    'export-preview': {'action', 'format'},
    'export': {'action', 'format', 'ticket', 'confirm'},
    'binding-options': {'action', 'format', 'content'},
    'binding-preview': {'action', 'format', 'content', 'template', 'login_code', 'choice'},
    'binding-apply': {'action', 'format', 'content', 'template', 'login_code', 'choice',
                      'ticket', 'bind_id', 'confirm'},
}


def _failure(code, **details):
    return dict(ok=False, code=code, **details)


def _ticket(app, request, binding):
    """Keep only digests and filesystem identities for five minutes, never file copies."""
    pending = app.__dict__.setdefault('_workspace_reviews', {})
    now = time.monotonic()
    for token, (deadline, _) in list(pending.items()):
        if deadline <= now:
            del pending[token]
    if 'ticket' in request:
        token = request['ticket']
        saved = pending.pop(token, None) if type(token) is str else None
        if request['confirm'] is not True or not saved or saved[1] != binding:
            raise store.WorkspaceStoreError('stale_plan')
        return None
    if len(pending) >= 8:
        del pending[next(iter(pending))]
    token = secrets.token_hex(24)
    pending[token] = (now + 300, binding)
    return token


def _export(app, request):
    fmt = request['format']
    if request.get('include_accounts', False):
        with app.personal.lock:
            if app.personal.closed or app.personal.sync.busy or app.personal.running:
                return _failure('busy')
            raw, summary = workspace_export.desktop_declaration(app.data, yaml=fmt == 'yaml', include_accounts=True)
    else:
        raw, summary = workspace_export.desktop_declaration(app.data, yaml=fmt == 'yaml')
    digest = hashlib.sha256(raw).hexdigest()
    ticket = _ticket(app, request, ('export', fmt, digest, store.canonical_sha256(summary)))
    result = dict(ok=True, format=fmt, sha256=digest, summary=summary, bytes=len(raw))
    if request['action'] == 'export-preview':
        return dict(result, status='preview', ticket=ticket)
    return dict(result, status='exported', content=raw.decode('utf-8'))


def _upload(request):
    fmt, text = request['format'], request['content']
    if type(text) is not str or not 0 < len(text) <= 4 * ((plans.MAX_BYTES + 2) // 3):
        raise plans.WorkspacePlanError('invalid_file')
    try:
        raw = base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error):
        raise plans.WorkspacePlanError('invalid_file') from None
    return plans.load_plan_bytes(raw, yaml=fmt == 'yaml')


def _binding(app, request):
    from . import accounts as workspace_accounts

    model = _upload(request)
    if request['action'] == 'binding-options':
        return dict(ok=True, status='options', sha256=model.source_sha256,
                    **workspace_accounts.desktop_options(app, model))
    alias, code, choice = (request[key] for key in ('template', 'login_code', 'choice'))
    if (type(alias) is not str or not workspace_accounts.ALIAS.fullmatch(alias)
            or type(code) is not str or not workspace_accounts.CODE.fullmatch(code)
            or type(choice) is not str or not plans._SHA256_RE.fullmatch(choice)):
        return _failure('invalid_request')

    def binding(bind_id):
        return ('account', request['format'], model.source_sha256, model.normalized_sha256,
                store.canonical_sha256([alias, code, choice, bind_id]))

    confirm = None
    if request['action'] == 'binding-apply':
        confirm = request['bind_id']
        if type(confirm) is not str or not plans._SHA256_RE.fullmatch(confirm):
            return _failure('invalid_request')
        _ticket(app, request, binding(confirm))
    report = workspace_accounts.bind(app.data, model, alias, code, confirm, desktop=app, choice=choice)
    if report['status'] == 'preview':
        report['ticket'] = _ticket(app, request, binding(report['bind_id']))
    return dict(ok=True, **report)


def _restore(app, request):
    name = request['name']
    if type(name) is not str or not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}', name):
        return _failure('invalid_name')
    fmt = request['format']
    model = _upload(request)
    source = workspace_upgrade.resolve_source_dir(app.data)
    target = workspace_upgrade.resolve_target_dir_for_upgrade(source.parent / ('workspace-' + name), source)
    parent = target.parent.lstat()
    if not store._is_private_dir(parent):
        return _failure('unsafe_parent')
    # Do not inspect the contents of an existing sibling, even if it is managed.
    try:
        target.lstat()
    except FileNotFoundError:
        pass
    else:
        return _failure('target_conflict', status='conflict')
    preview = plans.plan(target, model, yaml=fmt == 'yaml')
    if preview['status'] != 'create':
        return _failure('target_conflict', status='conflict')
    parent_id = (parent.st_dev, parent.st_ino)
    plan_id, policy_id = preview['plan_id'], preview.get('policy_id')
    binding = ('restore', fmt, plan_id, policy_id, parent_id)
    ticket = _ticket(app, request, binding)
    if request['action'] == 'plan':
        return dict(ok=True, status='create', folder=target.name, plan_id=plan_id, policy_id=policy_id,
                    ticket=ticket, sections=preview['sections'], sha256=model.source_sha256)
    if request['plan_id'] != plan_id or request['approve_policy'] != policy_id:
        return _failure('stale_plan')
    if bool(model.normalized_doc.get('account_plans')) != request.get('approve_accounts', False):
        return _failure('stale_plan')
    result = plans.apply(target, model, plan_id, approve_policy=policy_id,
                         yaml=fmt == 'yaml', expected_parent=parent_id)
    if result['status'] != 'created' or result['applied'] is not True:
        return _failure('target_conflict', status='conflict')
    return dict(ok=True, status='created', folder=target.name, sha256=model.source_sha256)


def handler(app, payload):
    """Return a JSON object for the authenticated desktop POST endpoint."""
    if (type(payload) is not dict or type(payload.get('action')) is not str
            or payload['action'] not in _FIELDS
            or payload.get('format') not in ('json', 'yaml')):
        return _failure('invalid_request')
    action = payload['action']
    optional = ({'include_accounts'} if action.startswith('export') else
                {'approve_accounts'} if action == 'apply' else set())
    if (set(payload) - optional != _FIELDS[action]
            or any(type(payload.get(key, False)) is not bool for key in optional)):
        return _failure('invalid_request')
    lock = app.__dict__.setdefault('_workspace_panel_lock', threading.Lock())
    if not lock.acquire(blocking=False):
        return _failure('busy')
    exporting = payload['action'].startswith('export')
    try:
        if action.startswith('binding-'):
            return _binding(app, payload)
        return _export(app, payload) if exporting else _restore(app, payload)
    except (plans.WorkspacePlanError, store.WorkspaceStoreError) as error:
        if error.code == 'target_conflict':
            return _failure('target_conflict', status='conflict')
        if error.code == 'invalid_file':
            return _failure('invalid_file')
        if error.code in ('stale_plan', 'stale_policy', 'source_changed', 'confirmation_mismatch'):
            return _failure('stale_plan')
        if action.startswith('binding-') and isinstance(error, store.WorkspaceStoreError):
            if error.code in ('account_plan_mismatch', 'runtime_plan_mismatch', 'unknown_account_alias'):
                return _failure('account_plan_mismatch')
            if error.code in ('busy', 'disconnect_first', 'missing_personal_store', 'invalid_personal_store',
                              'existing_lifetime_limit', 'existing_periodic_limit', 'unsettled_account',
                              'disable_automatic_first', 'account_already_bound', 'account_binding_mismatch',
                              'pending_changes', 'ambiguous_linked_login', 'too_many_linked_logins',
                              'unresolved_linked_login'):
                return _failure(error.code, changes=error.details.get('changes', {}))
        if error.code in ('invalid_data_path', 'target_overlaps_source', 'data_not_private', 'unsafe_path'):
            return _failure('unsafe_parent')
        if exporting:
            return _failure('not_portable', reason=error.code, section=error.section)
        if isinstance(error, plans.WorkspacePlanError):
            return _failure('invalid_plan', reason=error.code, section=error.section, index=error.index,
                            field=error.field)
        return _failure('storage_failed')
    except Exception:
        # SQLite and parser messages may contain paths or private settings.
        return _failure('not_portable' if exporting else 'storage_failed')
    finally:
        lock.release()
