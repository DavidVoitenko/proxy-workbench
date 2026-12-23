"""Export private Telegram settings offline or check your own MTProto endpoints by explicit request."""
from __future__ import annotations

import argparse
import asyncio
import base64
from contextlib import ExitStack, closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
from html import escape
from importlib.resources import files
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import sqlite3
import stat
import sys
import time
from urllib.parse import quote, unquote, urlencode

from proxy_workbench.base import admission as core, project_sign, route_policy
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.proxies.own import desk as personal
from . import probe as telegram_probe
from proxy_workbench.vpn import sensitive as vpn_sensitive
from proxy_workbench.base.storage.backup_guard import contains_credential
from proxy_workbench.base.local_files import local_path, publish_private_file
from proxy_workbench.base.secrets import Endpoint
from proxy_workbench.vpn.conflicts import read_export


MAX_BATCH = 32
_MT_FIELDS = {'server', 'port', 'secret'}
# Every spelling that Telegram apps open. Parsed as data, never requested.
_MT_LINK = re.compile(r'(?:tg:(?://)?|(?:https?://)?(?:www\.)?(?:t\.me|telegram\.(?:me|dog))/)proxy/?'
                      r'\?([^#]*)(?:#.*)?', re.I)


class ProfileError(ValueError):
    """Fixed codes only. No path, proxy URL or input fragment."""


@dataclass(frozen=True)
class _Measurement:
    endpoint: Endpoint
    checked: float
    deadline: float
    latency: float | None
    credentials: tuple[str, str] | None = field(default=None, repr=False)


def _stamp(path):
    info = path.lstat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _snapshot(source, error='invalid_result'):
    try:
        path = local_path(source)
        before = _stamp(path)
        raw = read_export(path)
        if before != _stamp(path):
            raise ProfileError('source_changed')
        return before, raw
    except ProfileError:
        raise
    except (OSError, ValueError, TypeError):
        raise ProfileError(error) from None


def _endpoint(uri):
    if contains_credential(uri):
        raise ProfileError('invalid_result')
    entry = personal.parse_entry(uri)
    endpoint = entry.endpoint
    if entry.username is not None or entry.password is not None or uri != endpoint.canonical:
        raise ProfileError('invalid_result')
    if endpoint.scheme != 'socks5':
        raise ProfileError('socks5_required')
    # Reject numeric shorthand, mapped IPv6 and ambiguous DNS names.
    host = route_policy._host(endpoint.host)
    if type(host) is str and vpn_sensitive._name(host) != host:
        raise ProfileError('invalid_result')
    return endpoint


def _measurement(row):
    if not row['min_target_reliability']:
        raise ProfileError('unconfirmed_result')
    endpoint = _endpoint(row['proxy'])
    checked = row['checked_at']
    deadline = min(row['valid_until'], checked + core.DEFAULT_MAX_AGE_SECONDS)
    return _Measurement(endpoint, checked, deadline, row['latency_ms'])


def _measurements(raw, batch, *, sort=True, allow_empty=False):
    try:
        rows = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if batch:
            if allow_empty and rows == []:
                return []
            if type(rows) is not list or not 1 <= len(rows) <= MAX_BATCH:
                raise ProfileError('invalid_batch_size')
        elif type(rows) is not list or len(rows) != 1:
            raise ProfileError('one_result_required')
        # The Fresh projection rejects unsafe URIs and invalid timestamps.
        # Require that it neither repairs a field nor omits extra metadata.
        if json.loads(exportsvc.render_current_results(rows, 'json')) != rows:
            raise ProfileError('invalid_result')
        results = [_measurement(row) for row in rows]
        if batch:
            if len({item.endpoint for item in results}) != len(results):
                raise ProfileError('duplicate_endpoint')
            if any(item.latency is None for item in results):
                raise ProfileError('latency_required')
            if sort:
                results.sort(key=lambda item: item.latency)
        return results
    except ProfileError:
        raise
    except (OSError, ValueError, TypeError, RecursionError, personal.PersonalError):
        raise ProfileError('invalid_result') from None


def _require_fresh(results):
    now = time.time()
    if any(not item.checked <= now < item.deadline for item in results):
        raise ProfileError('stale_result')


def qr_script(anchor):
    if anchor not in ('telegram', 'telegram-batch', 'whatsapp'):
        raise ProfileError('invalid_target')
    try:
        app = files('proxy_workbench').joinpath('ui', 'app.js').read_text(encoding='utf-8')
        start = app.index('function makeQR(')
        encoder = app[start:app.index('\n}', start) + 2]
    except (OSError, ValueError):
        raise ProfileError('qr_unavailable') from None
    # Keep input data out of the script. Each QR uses its own section's link.
    if anchor == 'telegram-batch':
        script = encoder + """
for (const section of document.querySelectorAll('section')) {
  const svg = makeQR(section.querySelector('a').getAttribute('href'));
  if (svg) section.querySelector('div').innerHTML = svg;
}
"""
    else:
        script = encoder + """
const link = document.getElementById('pwb-target').getAttribute('href');
const svg = makeQR(link);
if (svg) document.getElementById('qr').innerHTML = svg;
""".replace("pwb-target", anchor)
    digest = base64.b64encode(hashlib.sha256(script.encode('utf-8')).digest()).decode('ascii')
    return script, digest


def _utc(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')


def _socks_uri(endpoint, credentials):
    fields = dict(server=endpoint.host, port=endpoint.port)
    if credentials is not None:
        fields['user'], fields['pass'] = credentials
    return _link('socks', fields)


def _socks_section(item):
    endpoint = item.endpoint
    link = _socks_uri(endpoint, item.credentials)
    latency = f'{item.latency} ms' if item.latency is not None else 'unavailable'
    details = f"""<p>Recorded latency {latency}<br>
Checked {_utc(item.checked)}<br>
Measurement expires {_utc(item.deadline)}</p>"""
    return endpoint.authority, link, details


def _link(scheme, fields):
    link = f'tg://{scheme}?' + urlencode(fields, quote_via=quote)
    # Workbench makeQR uses byte mode, level M, up to version 10 (213 bytes).
    if len(link.encode('ascii')) > 213:
        raise ProfileError('qr_too_long')
    return link


def _link_section(number, authority, link, details='', *, grouped=False):
    heading = 'h3' if grouped else 'h2'
    suffix = f'-{number}' if number > 1 else ''
    return f"""<section>
<{heading}>{number}. <code>{escape(authority)}</code></{heading}>
{details}
<div id="qr{suffix}">Enable JavaScript to display the QR code.</div>
<p><a id="telegram{suffix}" rel="noreferrer" href="{escape(link, quote=True)}">Open in Telegram</a></p>
</section>
"""


def _page(results):
    return _render([_socks_section(item) for item in results], [], bool(results[0].credentials))


def _render(socks, mt, authenticated, *, sign=None):
    """One canonical template for export and offline verification of the entire document.

    `sign` is the line of the project that a saved page has. It depends on the computer that made the page."""
    grouped = bool(socks and mt)
    sections = '<h2>SOCKS5</h2>\n' if grouped else ''
    sections += ''.join(_link_section(i, *row, grouped=grouped) for i, row in enumerate(socks, 1))
    if grouped:
        sections += '<h2>MTProto</h2>\n'
    sections += ''.join(_link_section(i, *row, grouped=grouped) for i, row in enumerate(mt, len(socks) + 1))
    if mt:
        protocol = 'SOCKS5 and MTProto' if grouped else 'MTProto'
        warning = 'usernames, passwords and MTProto secrets' if authenticated else 'MTProto secrets'
        untested = 'Telegram identity, login or calls' if mt[0][2] else 'the MTProto handshake, the Telegram app or calls'
    else:
        protocol = 'SOCKS5'
        warning = 'usernames and passwords' if authenticated else ''
        untested = 'Telegram connectivity or calls'
    return _document(protocol, sections, len(socks) + len(mt), warning, untested,
                     project_sign.footer('en', link=False) if sign is None else sign)


def _document(protocol, sections, count, credentials, untested, sign):
    script, digest = qr_script('telegram-batch' if count > 1 else 'telegram')
    warning = (f'<p><strong>Links and QR codes contain plaintext {credentials}.</strong> '
               'Only use a trusted scanner on your own device.</p>' if credentials else '')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<title>Telegram {protocol} · Proxy Workbench</title></head>
<body><main><h1>Telegram {protocol}</h1>
{warning}<p>Keep this file private. Scan one code or open its link on your device.</p>
<p>Workbench did not test {untested}. Links have no automatic expiry.
Recheck the address before using an old link.</p>
{sections}{sign}</main><script>{script}</script></body></html>
""".encode('utf-8')


def export(source, output, *, confirmed=False, batch=False):
    """Publish exactly one new private HTML document after explicit consent."""
    if confirmed is not True:
        raise ProfileError('confirmation_required')
    if type(batch) is not bool:
        raise ProfileError('invalid_arguments')
    stamp, raw = _snapshot(source)
    results = _measurements(raw, batch)
    _require_fresh(results)
    try:
        target = local_path(output)
        if target.suffix.lower() != '.html':
            raise ProfileError('html_required')
        parent = target.parent.lstat()
        content = _page(results)
        if _snapshot(source, 'source_changed') != (stamp, raw):
            raise ProfileError('source_changed')
        _require_fresh(results)
        publish_private_file(target, content, expected_parent=parent)
    except ProfileError:
        raise
    except FileExistsError:
        raise ProfileError('output_exists') from None
    except (OSError, ValueError, TypeError, NotImplementedError):
        raise ProfileError('write_failed') from None
    status = dict(written=True, format='html', telegram_tested=False)
    if batch:
        status['count'] = len(results)
    return status


def _eligible(desk, item, task, rules):
    from proxy_workbench.proxies.own import history as personal_history
    from ..proxybroker import serve as proxybroker_serve
    if (not proxybroker_serve._fresh(item) or not item['proxy'].startswith('socks5://')
            or rules.match(item['proxy']) or not personal_history._number(item['latency_ms'])):
        return False
    # The summary excludes future events and averages latency. Match the
    # exact last attempt to the private row, including its recorded latency.
    stamp = item['checked_at']
    row = desk._db['file'].execute(
        'SELECT events FROM personal_history WHERE id=? AND revision=?',
        (item['id'], item['revision'])).fetchone()
    latest = [e for e in personal_history._events(row[0]) if e.at >= stamp] if row else []
    if len(latest) != 1 or (item['history']['trimmed_at'] or 0) >= stamp:
        return False
    event = latest[0]
    return (event.at == stamp and event.status == 'passed' and event.task == task
            and event.origin == 'https://telegram.org' and event.latency == item['latency_ms'])


def _candidates(desk, ids=None, *, items=None):
    from proxy_workbench.proxies.own import history as personal_history, profiles as personal_profiles
    from ..proxybroker import serve as proxybroker_serve
    from proxy_workbench.proxies.checks import engine as proxytool
    # Match the Telegram website preset, never a similarly named profile.
    task = personal_history.profile_id(dict(url='https://telegram.org/', statuses=[200], contains='Telegram'))
    if not any(row['id'] == task for row in personal_profiles.entries({'file': desk._db['file']})):
        raise ProfileError('profile_not_found')
    data = desk.path.parent
    proxybroker_serve._regular(data / 'denylist.txt', missing=True)
    rules = proxytool.load_local_denylist(data)
    if rules.error or rules.invalid:
        raise ProfileError('invalid_denylist')
    rows = {}
    if items is None:
        items = desk._items(access_ids=ids)
    for position, item in enumerate(items, 1):
        if not _eligible(desk, item, task, rules):
            continue
        endpoint = _endpoint(item['proxy'])
        # No password-derived value or access ID leaves the desk. A change
        # of vault, policy, account revision or measurement voids the token.
        binding = [desk._file.stamp, rules.digest, task, item['id'], item['revision'], item['checked_at']]
        token = hashlib.sha256(json.dumps(binding).encode()).hexdigest()[:32]
        public = dict(token=token, file_row=position, checked_at=item['checked_at'], latency_ms=item['latency_ms'])
        rows[token] = item, endpoint, public
    desk._file.require_current(desk._file.unlock_id)
    return rows


def _vault_measurement(desk, item, endpoint):
    store = desk._store('file')
    access = desk._access(store, item)
    with store.resolve(access.id, access_revision=item['revision']) as resolved:
        credentials = (personal._credential(resolved.username, 'socks5', login=True),
                       personal._credential(resolved.password, 'socks5'))
    stamp = item['checked_at']
    return _Measurement(endpoint, stamp, stamp + core.DEFAULT_MAX_AGE_SECONDS, item['latency_ms'], credentials)


def _vault_results(desk, rows, selected):
    if not rows.keys() >= set(selected):
        raise ProfileError('selection_changed')
    chosen = [rows[token] for token in selected]
    if len({endpoint for _, endpoint, _ in chosen}) != len(chosen):
        raise ProfileError('duplicate_endpoint')
    results = [_vault_measurement(desk, item, endpoint) for item, endpoint, _ in chosen]
    results.sort(key=lambda result: result.latency)
    _require_fresh(results)
    return chosen, results


def _desktop_mtproto(paths):
    from proxy_workbench.workspace import transfer as workspace_transfer
    source, checks, links = paths
    try:
        return _checked_mtproto(source, checks, links=links)
    except (ProfileError, workspace_transfer.WorkspaceTransferError, OSError, ValueError):
        # Do not disclose paths or distinguish missing files from invalid input.
        raise personal.PersonalError('telegram_checks') from None


def _desktop_preview(desk, body):
    if (set(body) - {'mtproto'} != {'ids', 'expected_accesses'} or type(body['ids']) is not list
            or not 1 <= len(body['ids']) <= personal.MAX_ROWS):
        raise personal.PersonalError('invalid_selection')
    desk._telegram_preview = None
    items = desk._selected(body)
    rows = []
    bindings = {}
    for proof, (item, endpoint, public) in _candidates(desk, items=items).items():
        if item.get('managed'):
            continue
        # Only this preview's random handles leave the desk. The position
        # indexes the submitted selection, including any ineligible entries.
        token = token_hex(16)
        bindings[token] = item['id'], proof, endpoint, item['latency_ms']
        rows.append(dict(token=token, position=public['file_row'], latency_ms=item['latency_ms'],
                         valid_until=item['checked_at'] + core.DEFAULT_MAX_AGE_SECONDS))
    rows.sort(key=lambda row: row['latency_ms'])
    result = dict(rows=rows, seconds=personal.PREVIEW_SECONDS, limit=MAX_BATCH)
    paths = receipt = None
    mt_bindings = {}
    if 'mtproto' in body:
        files = body['mtproto']
        if (type(files) is not dict or files.keys() != {'source', 'checks', 'links', 'confirm'}
                or type(files['links']) is not bool
                or any(type(files[k]) is not str or not Path(files[k]).is_absolute()
                       or os.name == 'nt' and not re.fullmatch('[a-zA-Z]:', Path(files[k]).drive)
                       for k in ('source', 'checks'))):
            raise personal.PersonalError('telegram_checks')
        if files['confirm'] is not True:
            raise personal.PersonalError('confirmation_required')
        if not rows:
            return result
        paths = files['source'], files['checks'], files['links']
        receipt, entries = _desktop_mtproto(paths)
        if not entries:
            raise personal.PersonalError('telegram_checks')
        result['mtproto'] = []
        for public, _, _ in sorted(entries.values(), key=lambda entry: (entry[0]['latency_ms'], entry[0]['file_row'])):
            token = token_hex(16)
            mt_bindings[token] = public['file_row']
            result['mtproto'].append(dict(public, token=token))
    if rows:
        # Keep paths and the checks fingerprint, never MTProto secrets.
        desk._telegram_preview = (time.monotonic() + personal.PREVIEW_SECONDS, bindings,
                                  mt_bindings, paths, receipt)
    return result


def _desktop_tokens(body):
    tokens = body.get('select')
    if (set(body) - {'confirm', 'confirm_credentials'} != {'select'}
            or type(tokens) is not list or not 1 <= len(tokens) <= MAX_BATCH
            or any(type(token) is not str or not re.fullmatch('[a-f0-9]{32}', token) for token in tokens)
            or len(set(tokens)) != len(tokens)):
        raise personal.PersonalError('invalid_selection')
    if body.get('confirm') is not True or body.get('confirm_credentials') is not True:
        raise personal.PersonalError('confirmation_required')
    return tokens


def _desktop_export(desk, body):
    tokens = _desktop_tokens(body)
    preview = desk._telegram_preview
    if not isinstance(preview, tuple):
        raise personal.PersonalError('telegram_stale')
    deadline, bindings, mt_bindings, paths, receipt = preview
    if not set(tokens) <= (bindings.keys() | mt_bindings.keys()):
        raise personal.PersonalError('telegram_stale')
    chosen = [bindings[token] for token in tokens if token in bindings]
    numbers = [mt_bindings[token] for token in tokens if token in mt_bindings]
    if not chosen or paths and not numbers:
        raise personal.PersonalError('invalid_selection')
    desk._telegram_preview = None

    def mt_selection():
        proof, entries = _desktop_mtproto(paths)
        if proof != receipt or not entries.keys() >= set(numbers):
            raise personal.PersonalError('telegram_stale')
        return sorted((entries[n] for n in numbers), key=lambda entry: entry[0]['latency_ms'])

    def current():
        rows = _candidates(desk, [key for key, *_ in chosen])
        for key, proof, endpoint, delay in chosen:
            if proof not in rows:
                raise personal.PersonalError('telegram_stale')
            item, address, _ = rows[proof]
            if (item.get('managed') or item['id'] != key or address != endpoint
                    or item['latency_ms'] != delay):
                raise personal.PersonalError('telegram_stale')
        if time.monotonic() >= deadline:
            raise personal.PersonalError('telegram_stale')
        return rows

    candidates = current()
    mt = mt_selection() if paths else []
    _, results = _vault_results(desk, candidates, [proof for _, proof, _, _ in chosen])
    content = _combined_page(results, mt) if mt else _page(results)
    if mt:
        mt_selection()
    current()
    _require_fresh(results)
    now = time.time()
    if any(not public['checked_at'] <= now < public['valid_until'] for public, _, _ in mt):
        raise personal.PersonalError('telegram_stale')
    return dict(filename='telegram-mixed.html' if mt else 'telegram-socks5.html',
                content=content.decode('utf-8'), count=len(results) + len(mt))


def desktop(desk, action, body):
    """Owner-only personal API. Caller holds the desk lock throughout."""
    from proxy_workbench.base import file_vault
    from proxy_workbench.gateway import group_plan
    from ..proxybroker import serve as proxybroker_serve
    from . import files as telegram_files
    if action == 'telegram-preview' and 'discard_refresh' in body:
        return telegram_files.discard_refresh(desk, body)
    if 'refresh' in body:
        return telegram_files.refresh(desk, action, body)
    if action == 'telegram-preview':
        desk._telegram_preview = None
    if action == 'telegram-preview' and 'files' in body:
        return telegram_files.preview(desk, body)
    if action == 'telegram-export' and isinstance(desk._telegram_preview, telegram_files.Preview):
        return telegram_files.export(desk, _desktop_tokens(body))
    if desk._file is None:
        raise personal.PersonalError('telegram_locked')
    try:
        group_plan._check_folder(desk.path.parent)
        proxybroker_serve._regular(desk._file.path)
    except (OSError, group_plan.PlanError, proxybroker_serve.ServeError):
        raise personal.PersonalError('vault_changed') from None
    try:
        if action == 'telegram-preview':
            return _desktop_preview(desk, body)
        return _desktop_export(desk, body)
    except ProfileError as exc:
        code = str(exc)
        if code not in ('profile_not_found', 'invalid_denylist', 'qr_too_long', 'duplicate_endpoint'):
            code = 'telegram_stale'
        raise personal.PersonalError(code) from None
    except file_vault.VaultError:
        raise personal.PersonalError('vault_changed') from None
    except proxybroker_serve.ServeError:
        raise personal.PersonalError('invalid_denylist') from None


def _from_vault(desk, selected, target, parent):
    from proxy_workbench.workspace import transfer as workspace_transfer
    rows = _candidates(desk)
    if not selected:
        preview = sorted((row for _, _, row in rows.values()), key=lambda row: row['latency_ms'])
        return dict(rows=preview)
    chosen, results = _vault_results(desk, rows, selected)

    def recheck():
        current = _candidates(desk, [item['id'] for item, _, _ in chosen])
        if not current.keys() >= set(selected):
            raise ProfileError('selection_changed')
        _require_fresh(results)

    workspace_transfer._publish_file(target, _page(results), parent, recheck)
    return dict(written=True, format='html', telegram_tested=False, count=len(results))


def _check_selection(args, source, token_pattern):
    checking = args.check_mtproto
    export = bool(args.select) and (not checking or bool(args.output))
    if (checking and (not args.select or not export and args.confirm_credentials)
            or len(source) != 1 or args.batch or len(args.output or ()) != int(export)
            or not args.select and (args.confirm or args.confirm_credentials)
            or len(args.select) > MAX_BATCH or len(set(args.select)) != len(args.select)
            or any(not re.fullmatch(token_pattern, token) for token in args.select)):
        raise ProfileError('invalid_arguments')
    # A refresh with Fresh JSON can lose its entire MTProto section.
    # In that case the reviewed output determines the disclosure requirement.
    credentials = not args.file or args.mtproto_checks and not args.refresh_page
    if args.select and (not args.confirm or checking and not args.confirm_network
                        or export and credentials and not args.confirm_credentials):
        raise ProfileError('confirmation_required')


def _vault_command(args):
    from proxy_workbench.base import file_vault, secrets
    from proxy_workbench.gateway import group_plan
    from ..proxybroker import serve as proxybroker_serve
    from proxy_workbench.proxies.checks import engine as proxytool
    from proxy_workbench.workspace import transfer as workspace_transfer
    from proxy_workbench.base.maintenance import exclusive_lock

    if not args.socks_links and not args.mtproto_checks and not args.refresh_page:
        _check_selection(args, args.data, '[a-f0-9]{32}')
    if not file_vault.supported():
        raise ProfileError('vault_unsupported')
    try:
        data = group_plan._check_folder(workspace_transfer._local_path(args.data[0]))
        target = parent = None
        if args.output:
            target = workspace_transfer._local_path(args.output[0])
            if target.suffix.lower() != '.html' or target.is_relative_to(data) or ':' in target.name:
                raise ProfileError('invalid_output')
            parent = group_plan._check_folder(target.parent).lstat()
            if target.exists():
                raise ProfileError('output_exists')
        lock = data / group_plan.LOCK
        proxybroker_serve._regular(lock, missing=True)
        proxybroker_serve._regular(data / file_vault.FILENAME)
        with ExitStack() as stack:
            try:
                stack.enter_context(exclusive_lock(lock))
            except RuntimeError:
                raise ProfileError('gui_or_manager_busy') from None
            desk = stack.enter_context(closing(personal.PersonalDesk(data, file_only=True)))
            proxybroker_serve._unlock(desk, args.passphrase_stdin)
            if args.mtproto_checks or args.refresh_page:
                return _combined(args, desk)
            if args.socks_links:
                return _socks_import(args, desk)
            return _from_vault(desk, args.select, target, parent)
    except ProfileError:
        raise
    except (group_plan.PlanError, workspace_transfer.WorkspaceTransferError, personal.PersonalError) as exc:
        raise ProfileError(exc.code) from None
    except (proxybroker_serve.ServeError, file_vault.VaultError) as exc:
        raise ProfileError(str(exc)) from None
    except (OSError, sqlite3.Error, TypeError, ValueError, RuntimeError, OverflowError, KeyError, IndexError,
            secrets.SecretError, proxytool.WorkbenchError):
        raise ProfileError('unavailable') from None


@dataclass(frozen=True)
class _MTProto:
    number: int
    endpoint: Endpoint = field(repr=False)
    secret: bytes = field(repr=False)
    link: str = field(repr=False)

    @property
    def authority(self):
        return self.endpoint.authority

    @property
    def kind(self):
        return telegram_probe.split_secret(self.secret).kind


def _mtproto_link(line):
    # Parse data only. Require the exact wrapper and literal keys before
    # decoding values once, so escaping cannot introduce another field.
    prefix, _, query = line.partition('?')
    if prefix not in ('tg://proxy', 'https://t.me/proxy') or query.count('&') != 2:
        raise ValueError
    fields = {}
    for part in query.split('&'):
        key, _, value = part.partition('=')
        if key not in _MT_FIELDS or key in fields or not value:
            raise ValueError
        fields[key] = unquote(value, encoding='ascii', errors='strict')
    if not re.fullmatch('[1-9][0-9]{0,4}', fields['port']):
        raise ValueError
    fields['port'] = int(fields['port'])
    secret = fields['secret']
    if re.fullmatch(r'(?![0-9a-fA-F]+\Z)[A-Za-z0-9_-]{22}(?:==)?', secret):
        # Only a canonical encoding of exactly 16 bytes. Never strip a
        # transport prefix or truncate an extended secret to fit.
        padded = secret[:22] + '=='
        decoded = base64.urlsafe_b64decode(padded)
        if base64.urlsafe_b64encode(decoded).decode('ascii') != padded:
            raise ValueError
        fields['secret'] = decoded.hex()
    return fields


def _plain_mtproto(entry, links):
    """The original contract of --mtproto and --mtproto-links: canonical plain entries."""
    if links:
        entry = _mtproto_link(entry)
    if type(entry) is not dict or entry.keys() != _MT_FIELDS:
        raise ValueError
    server, port, secret = entry['server'], entry['port'], entry['secret']
    host = route_policy._host(server)
    if (str(host) != server or (type(host) is str and vpn_sensitive._name(host) != host)
            or type(port) is not int or not 1 <= port <= 65535
            or type(secret) is not str or not re.fullmatch('[0-9a-fA-F]{32}', secret)):
        raise ValueError
    return host, port, bytes.fromhex(secret)


def _any_mtproto(entry):
    """A link or JSON object with a plain, dd or ee secret. Fixed reasons only."""
    if type(entry) is str:
        match = _MT_LINK.fullmatch(entry.strip())
        # Telegram ignores other parameters. None of them reach the output.
        pairs = [part.partition('=') for part in match[1].split('&')] if match else []
        pairs = [(key, unquote(value)) for key, _, value in pairs if key in _MT_FIELDS]
        entry = dict(pairs)
        if len(pairs) != 3 or entry.keys() != _MT_FIELDS:
            raise ProfileError('invalid_link')
        if re.fullmatch('[0-9]{1,5}', entry['port']):
            entry['port'] = int(entry['port'])
    if type(entry) is not dict or entry.keys() != _MT_FIELDS:
        raise ProfileError('invalid_entry')
    server, port = entry['server'], entry['port']
    if type(server) is str and re.fullmatch(r'\[[0-9a-fA-F.]*:[0-9a-fA-F:.]*\]', server):
        server = server[1:-1]
    code = 'invalid_server'
    try:
        host = route_policy._host(server)
        if type(host) is str and vpn_sensitive._name(host) != host:
            raise ValueError
        code = 'invalid_port'
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError
        code = 'invalid_secret'
        return host, port, telegram_probe.decode_secret(entry['secret'])
    except ValueError:
        raise ProfileError(code) from None


def _mtproto_entries(raw, links, plain):
    if plain:
        if not links:
            return json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        text = raw.decode('ascii').replace('\r\n', '\n').removesuffix('\n')
        return text.split('\n', MAX_BATCH) if text else []
    # An undecodable byte spoils its own line only.
    text = raw.decode('utf-8-sig', errors='replace').replace('\r\n', '\n').rstrip()
    if links is None:
        # No line of a JSON file is a bare link. A first line like "[my list]" spoils only itself.
        links = (text.lstrip()[:1] not in ('[', '{')
                 or any(_MT_LINK.fullmatch(line.strip()) for line in text.split('\n')))
    if links:
        return text.split('\n', MAX_BATCH) if text else []

    def fields(pairs):
        return dict(pairs) if len(dict(pairs)) == len(pairs) else None

    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=fields)


def _mtproto_rows(raw, stamp, *, links=False, plain=False, skipped=None):
    """Validated entries by selection token. `links=None` detects links or JSON.

    One bad entry refuses the file, unless a `skipped` list is there to receive
    its number and reason. `plain` accepts only canonical 16-byte secrets.
    """
    invalid = 'invalid_mtproto_link' if links else 'invalid_mtproto'
    try:
        entries = _mtproto_entries(raw, links, plain)
        if type(entries) is not list or not 1 <= len(entries) <= MAX_BATCH:
            raise ProfileError('invalid_batch_size')
        # Bind each selection to this entire file, including unselected rows.
        binding = hashlib.sha256(json.dumps(stamp).encode() + raw).digest()
        rows, seen = {}, set()
        for number, entry in enumerate(entries, 1):
            if skipped is not None and type(entry) is str and not entry.strip():
                continue
            try:
                host, port, secret = _plain_mtproto(entry, links) if plain else _any_mtproto(entry)
                server = str(host)
                if (server, port) in seen:
                    raise ProfileError('duplicate_endpoint')
                link = _link('proxy', dict(server=server, port=port, secret=telegram_probe.encode_secret(secret)))
            except ProfileError as error:
                if skipped is None:
                    raise
                skipped.append(dict(file_row=number, reason=str(error)))
                continue
            seen.add((server, port))
            endpoint = Endpoint('mtproto', server, port, getattr(host, 'version', None))
            token = 'mt-' + hashlib.sha256(binding + bytes([number])).hexdigest()[:32]
            rows[token] = _MTProto(number, endpoint, secret, link)
        return rows
    except ProfileError:
        raise
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise ProfileError(invalid) from None


def _private_path(value):
    from proxy_workbench.workspace import transfer as workspace_transfer
    path = workspace_transfer._local_path(value)
    parent = path.parent.lstat()
    if (any(':' in part for part in path.parts[1:]) or not workspace_transfer._real_directory(parent)
            or os.name != 'nt' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022)):
        raise ProfileError('unsafe_path')
    return path, parent


def _private_source(source):
    from proxy_workbench.workspace import transfer as workspace_transfer
    path, parent = _private_path(source)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ProfileError('unsafe_path')
    if os.name != 'nt' and (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) not in (0o400, 0o600)):
        raise ProfileError('source_not_private')
    raw, opened = workspace_transfer._read_regular_file(path, 64 * 1024)
    if workspace_transfer._stat_stamp(opened) != workspace_transfer._stat_stamp(info):
        raise ProfileError('source_changed')
    stamp = (str(path), parent.st_dev, parent.st_ino, workspace_transfer._stat_stamp(info))
    return raw, stamp


def _socks_link(line):
    prefix, _, query = line.partition('?')
    if prefix not in ('tg://socks', 'https://t.me/socks') or query.count('&') not in (1, 3):
        raise ValueError
    fields = {}
    for part in query.split('&'):
        key, _, value = part.partition('=')
        # Decode values once. Require escapes for delimiters, including a
        # literal plus, so re-encoding cannot silently change credentials.
        if (key not in ('server', 'port', 'user', 'pass') or key in fields
                or not re.fullmatch(r'(?:[A-Za-z0-9._~:-]|%[0-9A-Fa-f]{2})+', value)):
            raise ValueError
        fields[key] = unquote(value, errors='strict')
    server = fields.get('server', '')
    host = route_policy._host(server)
    if (str(host) != server or type(host) is str and vpn_sensitive._name(host) != host
            or not re.fullmatch('[1-9][0-9]{0,4}', fields.get('port', '')) or int(fields['port']) > 65535):
        raise ValueError
    endpoint = Endpoint('socks5', server, int(fields['port']), getattr(host, 'version', None))
    user, password = fields.get('user'), fields.get('pass')
    if user is not None:
        personal._credential(user, 'socks5', login=True)
        personal._credential(password, 'socks5')
        if '\ufffd' in user + password:
            raise ValueError
    _link('socks', fields)
    return personal.Entry(endpoint, user, password)


def _socks_rows(raw):
    try:
        text = raw.decode('ascii').replace('\r\n', '\n').removesuffix('\n')
        lines = text.split('\n', MAX_BATCH) if text else []
        if not 1 <= len(lines) <= MAX_BATCH:
            raise ProfileError('invalid_batch_size')
        rows = {}
        for number, line in enumerate(lines, 1):
            link = _socks_link(line)
            if link.endpoint in rows:
                raise ProfileError('duplicate_endpoint')
            rows[link.endpoint] = number, link
        return rows
    except ProfileError:
        raise
    except (ValueError, personal.PersonalError):
        raise ProfileError('invalid_socks_link') from None


def _socks_matches(args, desk, links):
    if desk is None:
        source = args.file[0]
        snapshot = _snapshot(source)
        results = _measurements(snapshot[1], batch=True)
        _require_fresh(results)

        def recheck():
            if _snapshot(source, 'source_changed') != snapshot:
                raise ProfileError('source_changed')
            _require_fresh(results)

        proof = hashlib.sha256(json.dumps(snapshot[0]).encode() + snapshot[1]).hexdigest()
        return {result.endpoint: (proof, result) for result in results
                if result.endpoint in links and links[result.endpoint][1].username is None}, recheck

    matches = {}
    for token, (item, endpoint, _) in _candidates(desk).items():
        if endpoint not in links:
            continue
        _, link = links[endpoint]
        if link.username is None:
            continue
        result = _vault_measurement(desk, item, endpoint)
        username, password = result.credentials
        if hmac.compare_digest(username.encode(), link.username.encode()) and hmac.compare_digest(
                password.encode(), link.password.encode()):
            if endpoint in matches:
                raise ProfileError('duplicate_endpoint')
            matches[endpoint] = token, result

    def recheck():
        current = _candidates(desk)
        if any(token not in current for token, _ in matches.values()):
            raise ProfileError('selection_changed')

    return matches, recheck


def _socks_import(args, desk=None):
    from proxy_workbench.workspace import transfer as workspace_transfer
    try:
        source = args.socks_links[0]
        snapshot = _private_source(source)
        links = _socks_rows(snapshot[0])
        matches, check_proof = _socks_matches(args, desk, links)
        rows = {}
        for endpoint, (proof, result) in matches.items():
            number, _ = links[endpoint]
            # No credential hash in the preview. File identity and the
            # exact check bind the row, and we compare credentials anew.
            binding = [snapshot[1], number, proof, endpoint.canonical]
            token = 's5-' + hashlib.sha256(json.dumps(binding).encode()).hexdigest()[:32]
            rows[token] = result, dict(file_row=number, token=token, checked_at=result.checked,
                                       latency_ms=result.latency)
        status = dict(protocol='socks5', telegram_tested=False)
        if not args.select:
            preview = sorted((row for _, row in rows.values()), key=lambda row: row['latency_ms'])
            return dict(status, rows=preview, unmatched=len(links) - len(rows))
        if not rows.keys() >= set(args.select):
            raise ProfileError('selection_changed')
        results = sorted((rows[token][0] for token in args.select), key=lambda result: result.latency)
        target, parent = _private_path(args.output[0])
        if target.suffix.lower() != '.html':
            raise ProfileError('html_required')
        if target.exists():
            raise ProfileError('output_exists')

        def recheck():
            check_proof()
            if _private_source(source) != snapshot:
                raise ProfileError('source_changed')
            if not os.path.samestat(_private_path(target)[1], parent):
                raise ProfileError('unsafe_path')
            _require_fresh(results)

        workspace_transfer._publish_file(target, _page(results), parent, recheck)
        return dict(status, written=True, format='html', count=len(results))
    except ProfileError:
        raise
    except workspace_transfer.WorkspaceTransferError as exc:
        raise ProfileError(exc.code) from None
    except FileNotFoundError:
        raise ProfileError('invalid_path') from None
    except (OSError, TypeError, ValueError, NotImplementedError):
        raise ProfileError('unavailable') from None


def _mtproto_source(source):
    return _private_source(source)


async def _check_mtproto(entries, current, repeat):
    first = await telegram_probe.check(entries, current)
    passed = [item for item, code, _, _ in first if code == 'response_received']
    checked = sum(code != 'not_started' for _, code, _, _ in first)
    status = dict(handshake_tested=True, checked=checked)
    if repeat:
        # Never repeat a failed request or start another round after a 429.
        second = []
        if passed and not any(code == 'rate_limited' for _, code, _, _ in first):
            second = await telegram_probe.check(passed, current)
        status['rechecked'] = sum(code != 'not_started' for _, code, _, _ in second)
        by_row = {item.number: (code, delay, meta) for item, code, delay, meta in second}

    rows = []
    for item, code, delay, meta in first:
        row = dict(file_row=item.number, result=code, latency_ms=delay, **meta)
        if repeat and code == 'response_received':
            result, latency, connection = by_row.get(item.number, ('not_started', None, dict(tcp_connected=False)))
            row = dict(file_row=item.number, result=result, latency_ms=latency, first_check=row, **connection)
            if result == 'response_received':
                row['worst_latency_ms'] = max(delay, latency)
        rows.append(row)
    if repeat:
        rows.sort(key=lambda row: (row.get('worst_latency_ms', float('inf')), row['file_row']))
    status.update(rows=rows, passed=sum(row['result'] == 'response_received' for row in rows))
    return status


def _mtproto_details(row):
    def timing(sample):
        return f'{sample["latency_ms"]} ms · {_utc(sample["checked_at"])}'

    if 'first_check' in row:
        return (f'<p>Source row {row["file_row"]} · Worst latency {row["worst_latency_ms"]} ms<br>'
                f'Initial MTProto reply · {timing(row["first_check"])}<br>'
                f'Recheck · {timing(row)}</p>')
    return f'<p>Initial MTProto reply · {timing(row)}</p>'


def _checks_tag(snapshot, rows):
    # A row number alone would silently authorize a replacement server.
    # Bind the timings to the same private source including its file identity.
    raw, stamp = snapshot
    key = hashlib.sha256(b'telegram-checks-v1\0' + json.dumps(stamp).encode() + raw).digest()
    return hmac.digest(key, json.dumps(rows, sort_keys=True).encode(), 'sha256').hex()


def _saved_checks(raw, snapshot, entries):
    try:
        saved = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if type(saved) is not dict or saved.keys() != {'rows', 'tag'}:
            raise ValueError
        rows = saved['rows']
        if (type(rows) is not list or not 1 <= len(rows) <= len(entries)
                or not hmac.compare_digest(saved['tag'], _checks_tag(snapshot, rows))):
            raise ValueError
        seen = set()
        for row in rows:
            number = row['file_row']
            if type(number) is not int or number not in entries or number in seen:
                raise ValueError
            seen.add(number)
            first = row.get('first_check', row)
            for sample in (first, row) if 'first_check' in row else (row,):
                latency = sample['latency_ms']
                if (sample['file_row'] != number or sample['result'] != 'response_received'
                        or sample['tcp_connected'] is not True or type(sample['checked_at']) is not int
                        or type(latency) not in (int, float) or not 0 <= latency <= sys.float_info.max):
                    raise ValueError
            if 'first_check' in row:
                if (first['checked_at'] > row['checked_at']
                        or row['worst_latency_ms'] != max(first['latency_ms'], row['latency_ms'])):
                    raise ValueError
            elif 'worst_latency_ms' in row:
                raise ValueError
        return rows
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError, AttributeError):
        raise ProfileError('invalid_mtproto_checks') from None


def _mtproto_evidence(path, checks_path, *, links):
    source = _mtproto_source(path)
    # The checks file names its rows. Entries that never passed do not matter here.
    entries = {item.number: item for item in _mtproto_rows(*source, links=links, skipped=[]).values()}
    saved = _private_source(checks_path)
    checks = _saved_checks(saved[0], source, entries)
    receipt = hashlib.sha256(json.dumps(saved[1]).encode() + saved[0]).hexdigest()
    return receipt, entries, checks


def _mtproto_timing(row):
    return {
        'file_row': row['file_row'], 'checked_at': row['checked_at'],
        'valid_until': row.get('first_check', row)['checked_at'] + core.DEFAULT_MAX_AGE_SECONDS,
        'latency_ms': row.get('worst_latency_ms', row['latency_ms']),
    }


def _checked_mtproto(path, checks_path, *, links):
    receipt, entries, checks = _mtproto_evidence(path, checks_path, links=links)
    now = time.time()
    results = {}
    for row in checks:
        number = row['file_row']
        public = _mtproto_timing(row)
        if public['checked_at'] <= now < public['valid_until']:
            results[number] = public, entries[number], row
    return receipt, results


def _mtproto_input(args):
    """The selected option and its form. None means links or JSON, detected from the file."""
    return (args.mtproto or args.mtproto_links or args.mtproto_any,
            None if args.mtproto_any else bool(args.mtproto_links))


def _combined_rows(args, desk):
    paths, links = _mtproto_input(args)
    receipt, mt = _checked_mtproto(paths[0], args.mtproto_checks[0], links=links)
    rows = {}
    now = time.time()

    def add(protocol, number, proof, checked, deadline, latency, value):
        if not checked <= now < deadline:
            return
        prefix = 's5m-' if protocol == 'socks5' else 'mtm-'
        binding = json.dumps([receipt, number, proof]).encode()
        token = prefix + hashlib.sha256(binding).hexdigest()[:32]
        public = dict(protocol=protocol, file_row=number, token=token, checked_at=checked,
                      valid_until=deadline, latency_ms=latency)
        rows[token] = public, value

    if desk is None:
        stamp, raw = _snapshot(args.file[0])
        proof = hashlib.sha256(json.dumps(stamp).encode() + raw).hexdigest()
        for number, result in enumerate(_measurements(raw, batch=True, sort=False), 1):
            add('socks5', number, proof, result.checked, result.deadline, result.latency, result)
    else:
        for proof, (item, endpoint, public) in _candidates(desk).items():
            checked = public['checked_at']
            add('socks5', public['file_row'], proof, checked, checked + core.DEFAULT_MAX_AGE_SECONDS,
                public['latency_ms'], (item, endpoint))

    for public, item, row in mt.values():
        add('mtproto', public['file_row'], 'mtproto', public['checked_at'], public['valid_until'],
            public['latency_ms'], (item, row))
    return rows


def _combined_page(socks, mt):
    rows = []
    for public, item, row in mt:
        details = _mtproto_details(row)
        if socks:
            details += f'<p>Measurement expires {_utc(public["valid_until"])}</p>'
        rows.append((item.authority, item.link, details))
    return _render([_socks_section(item) for item in socks], rows, bool(socks and socks[0].credentials))


def _refresh_vault(desk, previous, rows, binding):
    # Match the saved login and the *current* verifier. Never resolve a
    # replacement password, including after a rotation that reset the check.
    store = desk._store('file')
    wanted = {endpoint.canonical: old for endpoint, old in previous.items() if isinstance(old, personal.Entry)}
    matches = []
    # A running Desktop can also have session and system accounts for
    # these endpoints. Only file rows can authorize a credential match.
    accounts = (item for item in desk._items() if item['storage'] == 'file')
    for number, item in enumerate(accounts, 1):
        old = wanted.get(item['proxy'])
        if (old is None or not item['auth'] or item.get('managed')
                or item['status'] in ('delete_pending', 'unavailable')):
            continue
        access = desk._access(store, item)
        account = store.vault.get(access.secret_ref)
        if account.revision != access.access_revision:
            raise ProfileError('invalid_record')
        public = rows[old.endpoint]
        if account.username != old.username:
            if 'file_row' not in public:
                public['status'] = 'changed'
            continue
        if 'file_row' in public:
            raise ProfileError('duplicate_endpoint')
        public.update(status='removed', file_row=number)
        if not account.matches(old.password):
            public['status'] = 'changed'
            continue
        checked = item['checked_at']
        if (item['status'] == 'passed' and type(checked) in (float, int)
                and not checked <= time.time() < checked + core.DEFAULT_MAX_AGE_SECONDS):
            public['status'] = 'stale'
        matches.append(item)

    binding.append(desk._file.stamp)
    try:
        candidates = _candidates(desk, items=matches)
    except ProfileError as exc:
        if str(exc) != 'profile_not_found':
            raise
        return {}
    results = {}
    for proof, (item, endpoint, _) in candidates.items():
        binding.append(proof)
        old = previous[endpoint]
        checked = item['checked_at']
        results[endpoint] = _Measurement(endpoint, checked, checked + core.DEFAULT_MAX_AGE_SECONDS,
                                         item['latency_ms'], (old.username, old.password))
    return results


def _refresh_plan(args, desk):
    paths, links = _mtproto_input(args)
    return _refresh_page(args.refresh_page[0], args.file and args.file[0], desk,
                         args.mtproto_checks and paths[0],
                         args.mtproto_checks and args.mtproto_checks[0], links)


def _refresh_page(path, fresh, desk, source, checks_path, links, *, desktop=False):
    from . import receive as telegram_receive
    from proxy_workbench.workspace import transfer as workspace_transfer
    raw, stamp = _private_source(path)
    try:
        if Path(path).suffix.lower() != '.html':
            raise ValueError
        previous = {entry.endpoint: entry for entry in telegram_receive._parse(raw.decode('utf-8'))}
    except (ValueError, personal.PersonalError):
        raise ProfileError('telegram_page') from None
    socks_links = [entry for entry in previous.values() if isinstance(entry, personal.Entry)]
    has_socks_source = bool(fresh) or desk is not None
    if (bool(socks_links) != has_socks_source
            or socks_links and (socks_links[0].username is not None) != (desk is not None)
            or (len(socks_links) < len(previous)) != bool(checks_path)):
        raise ProfileError('page_sources_required')

    # The receipt binds the entire reviewed list, even excluded rows. Never
    # hash a plaintext page or a SOCKS5 password into a public token.
    binding = [stamp, [endpoint.canonical for endpoint in previous]]
    if desktop:
        # Only a single-use random handle reaches Desktop. Its server-side
        # receipt also covers byte changes on coarse timestamp filesystems.
        binding.append(hashlib.sha256(raw).hexdigest())
    rows = {endpoint: {'page_row': i, 'protocol': endpoint.scheme, 'status': 'removed'}
            for i, endpoint in enumerate(previous, 1)}
    measurements, replies = {}, {}
    if fresh:
        if desktop:
            data, info = workspace_transfer._read_regular_file(workspace_transfer._local_path(fresh), 2 * 1024 * 1024)
            fresh_stamp = workspace_transfer._stat_stamp(info)
        else:
            fresh_stamp, data = _snapshot(fresh)
        binding.append([fresh_stamp, hashlib.sha256(data).hexdigest()])
        for number, item in enumerate(_measurements(data, batch=True, sort=False, allow_empty=True), 1):
            if item.endpoint in previous:
                rows[item.endpoint]['file_row'] = number
                measurements[item.endpoint] = item
    elif desk is not None:
        measurements = _refresh_vault(desk, previous, rows, binding)
    if checks_path:
        receipt, entries, checks = _mtproto_evidence(source, checks_path, links=links)
        binding.append(receipt)
        checked = {r['file_row']: r for r in checks}
        for number, entry in entries.items():
            if entry.endpoint not in previous:
                continue
            row = rows[entry.endpoint]
            row['file_row'] = number
            if not hmac.compare_digest(entry.secret, previous[entry.endpoint].secret):
                row['status'] = 'changed'
            elif number in checked:
                replies[entry.endpoint] = _mtproto_timing(checked[number]), entry, checked[number]

    now = time.time()
    socks, mt = [], []
    for endpoint, row in rows.items():
        if endpoint in measurements:
            result = measurements[endpoint]
            timing = {'checked_at': result.checked, 'valid_until': result.deadline, 'latency_ms': result.latency}
        elif endpoint in replies:
            timing = replies[endpoint][0]
        else:
            continue
        if not timing['checked_at'] <= now < timing['valid_until']:
            row['status'] = 'stale'
            continue
        row.update(timing, status='current')
        if endpoint in replies:
            mt.append(replies[endpoint])
        else:
            socks.append(measurements[endpoint])
    socks.sort(key=lambda result: result.latency)
    mt.sort(key=lambda result: result[0]['latency_ms'])
    status = {
        'rows': list(rows.values()), 'count': len(socks) + len(mt), 'socks5': len(socks), 'mtproto': len(mt),
        'telegram_tested': False, 'credentials_required': bool(mt or socks and socks[0].credentials),
    }
    if socks or mt:
        status['token'] = 'page-' + hashlib.sha256(json.dumps([binding, status]).encode()).hexdigest()[:32]
    return status, socks, mt


def _combined_selection(args, desk):
    rows = _combined_rows(args, desk)
    if not args.select:
        preview = sorted((public for public, _ in rows.values()),
                         key=lambda r: (r['protocol'] != 'socks5', r['latency_ms'], r['file_row']))
        return {'protocol': 'mixed', 'telegram_tested': False, 'rows': preview}, [], []
    if not set(args.select) <= rows.keys():
        raise ProfileError('selection_changed')
    chosen = sorted((rows[token] for token in args.select), key=lambda pair: pair[0]['latency_ms'])
    socks, mt = [], []
    for public, value in chosen:
        if public['protocol'] == 'socks5':
            socks.append(_vault_measurement(desk, *value) if desk is not None else value)
        else:
            mt.append((public, *value))
    if not socks or not mt:
        raise ProfileError('both_protocols_required')
    if len({item.endpoint for item in socks}) != len(socks):
        raise ProfileError('duplicate_endpoint')
    return {'protocol': 'mixed', 'telegram_tested': False}, socks, mt


def _combined(args, desk=None):
    from proxy_workbench.workspace import transfer as workspace_transfer
    try:
        plan = _refresh_plan if args.refresh_page else _combined_selection
        status, socks, mt = plan(args, desk)
        if not args.select:
            return status
        if args.refresh_page:
            if status.get('token') != args.select[0]:
                raise ProfileError('selection_changed')
            if status['credentials_required'] and not args.confirm_credentials:
                raise ProfileError('confirmation_required')
        target, parent = _private_path(args.output[0])
        if target.suffix.lower() != '.html':
            raise ProfileError('html_required')
        if target.exists():
            raise ProfileError('output_exists')

        def recheck():
            if args.refresh_page:
                if _refresh_plan(args, desk) != (status, socks, mt):
                    raise ProfileError('selection_changed')
            elif not set(args.select) <= _combined_rows(args, desk).keys():
                raise ProfileError('selection_changed')
            if not os.path.samestat(_private_path(target)[1], parent):
                raise ProfileError('unsafe_path')
            _require_fresh(socks)
            now = time.time()
            if any(not row['checked_at'] <= now < row['valid_until'] for row, _, _ in mt):
                raise ProfileError('stale_result')

        content = _combined_page(socks, mt)
        workspace_transfer._publish_file(target, content, parent, recheck)
        kind = 'mixed' if socks and mt else 'socks5' if socks else 'mtproto'
        return {'protocol': kind, 'telegram_tested': False, 'written': True, 'format': 'html',
                'count': len(socks) + len(mt), 'socks5': len(socks), 'mtproto': len(mt)}
    except ProfileError:
        raise
    except workspace_transfer.WorkspaceTransferError as exc:
        raise ProfileError(exc.code) from None
    except FileNotFoundError:
        raise ProfileError('invalid_path') from None
    except (OSError, TypeError, ValueError, NotImplementedError):
        raise ProfileError('unavailable') from None


def _mtproto_command(args):
    from proxy_workbench.workspace import transfer as workspace_transfer
    if args.passphrase_stdin:
        raise ProfileError('invalid_arguments')
    paths, links = _mtproto_input(args)
    _check_selection(args, paths, 'mt-[a-f0-9]{32}')
    try:
        source = paths[0]
        snapshot = _mtproto_source(source)
        skipped = [] if args.mtproto_any else None
        rows = _mtproto_rows(*snapshot, links=links, plain=skipped is None, skipped=skipped)
        status = dict(protocol='mtproto', handshake_tested=False, telegram_tested=False)
        if skipped is not None:
            status['skipped'] = skipped
            if not args.select:
                return dict(status, rows=[dict(file_row=item.number, token=token, secret_kind=item.kind)
                                          for token, item in rows.items()])
        if not args.select:
            return dict(status, rows=[dict(file_row=i, token=token) for i, token in enumerate(rows, 1)])
        if not set(args.select) <= rows.keys():
            raise ProfileError('selection_changed')
        destination = args.output or args.save_checks
        if destination:
            target, parent = _private_path(destination[0])
            if args.save_checks and target.suffix.lower() != '.json':
                raise ProfileError('json_required')
            if args.output and target.suffix.lower() != '.html':
                raise ProfileError('html_required')
            if target.exists():
                raise ProfileError('output_exists')

        def recheck():
            if _mtproto_source(source) != snapshot:
                raise ProfileError('source_changed')
            if destination and not os.path.samestat(_private_path(target)[1], parent):
                raise ProfileError('unsafe_path')

        selected = [rows[token] for token in args.select]
        details = {}
        if args.check_mtproto:
            status.update(asyncio.run(_check_mtproto(selected, recheck, args.recheck_passed)))
            if not destination or not status['passed']:
                return dict(status, written=False)
            by_row = {item.number: item for item in selected}
            successful = [row for row in status['rows'] if row['result'] == 'response_received']
            if args.save_checks:
                content = json.dumps(dict(rows=successful, tag=_checks_tag(snapshot, successful))).encode()
                workspace_transfer._publish_file(target, content, parent, recheck)
                return dict(status, written=True, format='json', count=len(successful))
            selected = [by_row[row['file_row']] for row in successful]
            details = {row['file_row']: _mtproto_details(row) for row in successful}
        sections = [(item.authority, item.link, details.get(item.number, '')) for item in selected]
        content = _render([], sections, False)
        workspace_transfer._publish_file(target, content, parent, recheck)
        return dict(status, written=True, format='html', count=len(selected))
    except ProfileError:
        raise
    except workspace_transfer.WorkspaceTransferError as exc:
        raise ProfileError(exc.code) from None
    except FileNotFoundError:
        raise ProfileError('invalid_path') from None
    except (OSError, TypeError, ValueError, NotImplementedError):
        raise ProfileError('unavailable') from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ProfileError('invalid_arguments')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench telegram-profile', description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--file', action='append', metavar='PATH', help='Fresh JSON file without credentials')
    source.add_argument('--data', action='append', metavar='DIR',
                        help='Preview eligible personal.pwv entries in a stopped Workbench folder')
    mt = parser.add_mutually_exclusive_group()
    mt.add_argument('--mtproto', action='append', metavar='PATH',
                    help='Preview your private MTProto JSON file offline (no handshake or app test)')
    mt.add_argument('--mtproto-links', action='append', metavar='PATH',
                    help='Preview a private local file with one personal tg://proxy or https://t.me/proxy link per line')
    mt.add_argument('--mtproto-any', action='append', metavar='PATH',
                    help='Preview private links or JSON with plain, dd (random padding) and ee (fake TLS) secrets. '
                         'Unusable rows are listed in "skipped" and do not refuse the file')
    parser.add_argument('--refresh-page', action='append', metavar='HTML',
                        help='Preview current matches for your private Workbench page offline. '
                             'Use --select with the single preview token to approve all current rows')
    parser.add_argument('--socks-links', action='append', metavar='PATH',
                        help='Match private tg://socks or https://t.me/socks links offline against --file or --data')
    parser.add_argument('--select', nargs='+', action='extend', default=[], metavar='TOKEN',
                        help=f'Select 1–{MAX_BATCH} preview tokens. Combined pages rank each protocol by latency')
    parser.add_argument('--save-checks', action='append', metavar='PATH',
                        help='With --check-mtproto, save successful measurements in a new private .json file')
    parser.add_argument('--mtproto-checks', action='append', metavar='PATH',
                        help='Use saved checks with their MTProto source for a combined page or --refresh-page')
    parser.add_argument('--check-mtproto', action='store_true',
                        help='Ask selected owner MTProxies for one initial MTProto response and rank by latency')
    parser.add_argument('--recheck-passed', action='store_true',
                        help='With --check-mtproto, check responders once more and rank double successes by worst latency')
    parser.add_argument('--confirm-network', action='store_true',
                        help='Allow DNS and one connection per MTProxy per check, revealing your network address')
    parser.add_argument('--passphrase-stdin', action='store_true', help='Read vault passphrase from a pipe')
    parser.add_argument('--confirm-credentials', action='store_true',
                        help='Allow plaintext credentials or MTProto secrets in selected links and QR codes')
    parser.add_argument('--output', action='append', metavar='PATH', help='New private .html file')
    parser.add_argument('--batch', action='store_true',
                        help=f'Export up to {MAX_BATCH} distinct results in ascending latency order')
    parser.add_argument('--confirm', action='store_true',
                        help='Confirm ownership of selected addresses (no credentials for --file)')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        project_sign.use((args.data or [None])[0])
        mt, _ = _mtproto_input(args)
        socks = args.file or args.data
        if args.refresh_page:
            if (not (mt or socks) or bool(args.mtproto_checks) != bool(mt)
                    or any(len(paths or ()) > 1 for paths in (mt, socks, args.mtproto_checks, args.select))
                    or args.socks_links or args.check_mtproto or args.recheck_passed or args.save_checks
                    or args.confirm_network or args.passphrase_stdin and not args.data
                    or args.file and not mt and args.confirm_credentials):
                raise ProfileError('invalid_arguments')
            _check_selection(args, args.refresh_page, 'page-[a-f0-9]{32}')
            result = _vault_command(args) if args.data else _combined(args)
        elif (not (mt or socks) or bool(args.mtproto_checks) != bool(mt and socks)
                or args.check_mtproto and (not mt or socks)
                or (args.confirm_network or args.recheck_passed or args.save_checks) and not args.check_mtproto
                or args.save_checks and (len(args.save_checks) != 1 or args.output)):
            raise ProfileError('invalid_arguments')
        elif args.mtproto_checks:
            if (len(args.mtproto_checks) != 1 or len(mt) != 1 or args.socks_links
                    or args.file and args.passphrase_stdin):
                raise ProfileError('invalid_arguments')
            _check_selection(args, socks, '(?:s5m|mtm)-[a-f0-9]{32}')
            result = _vault_command(args) if args.data else _combined(args)
        elif args.socks_links:
            if (len(args.socks_links) != 1 or not (args.file or args.data)
                    or args.file and (args.confirm_credentials or args.passphrase_stdin)):
                raise ProfileError('invalid_arguments')
            _check_selection(args, args.data or args.file, 's5-[a-f0-9]{32}')
            result = _vault_command(args) if args.data else _socks_import(args)
        elif args.data:
            result = _vault_command(args)
        elif mt:
            result = _mtproto_command(args)
        else:
            if (len(args.file) != 1 or len(args.output or ()) != 1 or args.select
                    or args.passphrase_stdin or args.confirm_credentials):
                raise ProfileError('invalid_arguments')
            result = export(args.file[0], args.output[0], confirmed=args.confirm, batch=args.batch)
    except ProfileError as error:
        print(json.dumps(dict(error=str(error))), file=sys.stderr)
        return 2
    print(json.dumps(result))
    if args.check_mtproto and result['passed'] < len(args.select):
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
