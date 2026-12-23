"""Offline Desktop selection from the owner's Fresh download and MTProto checks."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import time

from proxy_workbench.proxies.own import desk as personal
from . import profile
from proxy_workbench.workspace import transfer as workspace_transfer


@dataclass(frozen=True, repr=False)
class Preview:
    deadline: float
    files: dict
    receipt: tuple
    indices: dict


def _read(files):
    """Keep row numbers relative to the source files, even when a filter is in use."""
    rows, receipt = {}, []
    try:
        if files['fresh']:
            path = workspace_transfer._local_path(files['fresh'])
            raw, info = workspace_transfer._read_regular_file(path, 2 * 1024 * 1024)
            receipt.append(hashlib.sha256(json.dumps(workspace_transfer._stat_stamp(info)).encode() + raw).digest())
            results = profile._measurements(raw, batch=True, sort=False)
            links = None
            if files['socks_links']:
                text, stamp = profile._private_source(files['socks_links'])
                receipt.append(hashlib.sha256(json.dumps(stamp).encode() + text).digest())
                links = profile._socks_rows(text)
            for number, item in enumerate(results, 1):
                if links is not None and (item.endpoint not in links or links[item.endpoint][1].username is not None):
                    continue
                if not item.checked <= time.time() < item.deadline:
                    continue
                profile._socks_uri(item.endpoint, None)
                public = dict(file_row=number, latency_ms=item.latency, checked_at=item.checked,
                              valid_until=item.deadline)
                rows['socks5', number] = public, item
        if files['source']:
            proof, entries = profile._checked_mtproto(files['source'], files['checks'], links=files['links'])
            receipt.append(proof)
            for number, entry in entries.items():
                rows['mtproto', number] = entry[0], entry
    except (OSError, ValueError, TypeError, workspace_transfer.WorkspaceTransferError):
        raise personal.PersonalError('telegram_files') from None
    return tuple(receipt), rows


def _validate_paths(files, paths):
    for key in paths:
        path = files[key]
        if (type(path) is not str or path and (not Path(path).is_absolute()
                or os.name == 'nt' and not re.fullmatch('[a-zA-Z]:', Path(path).drive)
                or any(':' in part for part in Path(path).parts[1:]))):
            raise personal.PersonalError('telegram_files')


def preview(desk, body):
    desk._telegram_preview = None
    if body.get('confirm') is not True:
        raise personal.PersonalError('confirmation_required')
    files = body['files']
    paths = ('fresh', 'socks_links', 'source', 'checks')
    if (set(body) != {'files', 'confirm'} or type(files) is not dict
            or set(files) != {*paths, 'links'} or type(files['links']) is not bool):
        raise personal.PersonalError('invalid_request')
    _validate_paths(files, paths)
    if (not (files['fresh'] or files['source']) or files['socks_links'] and not files['fresh']
            or bool(files['source']) != bool(files['checks']) or files['links'] and not files['source']):
        raise personal.PersonalError('telegram_files')
    receipt, rows = _read(files)
    if not rows:
        raise personal.PersonalError('telegram_files')
    indices = {}
    results = dict(rows=[], mtproto=[], limit=profile.MAX_BATCH, seconds=personal.PREVIEW_SECONDS)
    for key, (public, _) in sorted(rows.items(), key=lambda row: (row[1][0]['latency_ms'], row[0][1])):
        token = token_hex(16)
        indices[token] = key
        results['rows' if key[0] == 'socks5' else 'mtproto'].append(dict(public, token=token))
    desk._telegram_preview = Preview(time.monotonic() + personal.PREVIEW_SECONDS, files.copy(), receipt, indices)
    return results


def export(desk, tokens):
    plan = desk._telegram_preview
    desk._telegram_preview = None
    if not plan.indices.keys() >= set(tokens):
        raise personal.PersonalError('telegram_stale')
    keys = [plan.indices[token] for token in tokens]

    def current():
        if time.monotonic() >= plan.deadline:
            raise personal.PersonalError('telegram_stale')
        receipt, rows = _read(plan.files)
        now = time.time()
        if (receipt != plan.receipt or not rows.keys() >= set(keys) or time.monotonic() >= plan.deadline
                or any(not rows[k][0]['checked_at'] <= now < rows[k][0]['valid_until'] for k in keys)):
            raise personal.PersonalError('telegram_stale')
        return rows

    rows = current()
    socks, mt = [], []
    for key in sorted(keys, key=lambda k: rows[k][0]['latency_ms']):
        (socks if key[0] == 'socks5' else mt).append(rows[key][1])
    try:
        content = profile._combined_page(socks, mt)
    except profile.ProfileError:
        raise personal.PersonalError('telegram_files') from None
    current()
    kind = 'mixed' if socks and mt else 'socks5' if socks else 'mtproto'
    return dict(filename=f'telegram-{kind}.html', content=content.decode('utf-8'), count=len(tokens))


@dataclass(frozen=True, repr=False)
class _Refresh:
    deadline: float
    token: str
    inputs: bytes
    receipt: str


def discard_refresh(desk, body):
    # A late cancellation must not clear a newer review from another panel.
    if set(body) != {'discard_refresh'} or type(body['discard_refresh']) is not str:
        raise personal.PersonalError('invalid_request')
    plan = desk._telegram_preview
    if isinstance(plan, _Refresh) and body['discard_refresh'] == plan.token:
        desk._telegram_preview = None
    return {}


def refresh(desk, action, body):
    """Reuse the CLI's complete review. Keep no source paths, page text or credentials."""
    from proxy_workbench.base import file_vault, secrets
    from proxy_workbench.gateway import group_plan
    from ..proxybroker import serve as proxybroker_serve

    preview = action == 'telegram-preview'
    plan = desk._telegram_preview
    desk._telegram_preview = None
    files = body['refresh']
    paths = ('page', 'fresh', 'source', 'checks')
    if (type(files) is not dict or set(files) != {*paths, 'links', 'vault'}
            or type(files['links']) is not bool or type(files['vault']) is not bool):
        raise personal.PersonalError('invalid_request')
    _validate_paths(files, paths)
    if (not files['page'] or not (files['fresh'] or files['vault'] or files['source'])
            or files['vault'] and files['fresh'] or bool(files['source']) != bool(files['checks'])
            or files['links'] and not files['source']):
        raise personal.PersonalError('telegram_files')
    inputs = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).digest()
    if preview:
        if set(body) != {'refresh', 'confirm'} or body['confirm'] is not True:
            raise personal.PersonalError('confirmation_required')
    else:
        tokens = profile._desktop_tokens({k: v for k, v in body.items() if k != 'refresh'})
        if (not isinstance(plan, _Refresh) or tokens != [plan.token] or inputs != plan.inputs
                or time.monotonic() >= plan.deadline):
            raise personal.PersonalError('telegram_page_changed')

    def review():
        if files['vault']:
            if desk._file is None:
                raise personal.PersonalError('telegram_locked')
            group_plan._check_folder(desk.path.parent)
            proxybroker_serve._regular(desk._file.path)
            desk._file.require_current(desk._file.unlock_id)
        return profile._refresh_page(files['page'], files['fresh'], desk if files['vault'] else None,
                                     files['source'], files['checks'], files['links'], desktop=True)

    try:
        status, socks, mt = review()
        if preview:
            if status.get('token'):
                token = token_hex(16)
                desk._telegram_preview = _Refresh(time.monotonic() + personal.PREVIEW_SECONDS, token,
                                                  inputs, status['token'])
                status['token'] = token
            return dict(status, seconds=personal.PREVIEW_SECONDS)
        if status.get('token') != plan.receipt or time.monotonic() >= plan.deadline:
            raise personal.PersonalError('telegram_page_changed')
        content = profile._combined_page(socks, mt)
        if review() != (status, socks, mt) or time.monotonic() >= plan.deadline:
            raise personal.PersonalError('telegram_page_changed')
        now = time.time()
        if any(row['status'] == 'current' and not row['checked_at'] <= now < row['valid_until']
               for row in status['rows']):
            raise personal.PersonalError('telegram_page_changed')
        return dict(filename='telegram-updated.html', content=content.decode('utf-8'), count=status['count'])
    except (file_vault.VaultError, secrets.SecretError, group_plan.PlanError):
        raise personal.PersonalError('vault_changed') from None
    except (OSError, ValueError, TypeError, workspace_transfer.WorkspaceTransferError) as exc:
        if preview and isinstance(exc, profile.ProfileError) and str(exc) == 'telegram_page':
            raise personal.PersonalError('telegram_page') from None
        raise personal.PersonalError('telegram_files' if preview else 'telegram_page_changed') from None
