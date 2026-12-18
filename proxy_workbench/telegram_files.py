"""Offline Desktop selection from the owner's Fresh download and MTProto checks."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import time

from . import personal, telegram_profile as profile, workspace_transfer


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


def preview(desk, body):
    desk._telegram_preview = None
    if body.get('confirm') is not True:
        raise personal.PersonalError('confirmation_required')
    files = body['files']
    paths = ('fresh', 'socks_links', 'source', 'checks')
    if (set(body) != {'files', 'confirm'} or type(files) is not dict
            or set(files) != {*paths, 'links'} or type(files['links']) is not bool):
        raise personal.PersonalError('invalid_request')
    for key in paths:
        path = files[key]
        if (type(path) is not str or path and (not Path(path).is_absolute()
                or os.name == 'nt' and not re.fullmatch('[a-zA-Z]:', Path(path).drive)
                or any(':' in part for part in Path(path).parts[1:]))):
            raise personal.PersonalError('telegram_files')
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
