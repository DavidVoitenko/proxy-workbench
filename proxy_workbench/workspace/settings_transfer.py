"""Encrypt, decrypt or merge portable Workbench exports into a new file."""
from __future__ import annotations

import argparse
from contextlib import closing
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
import unicodedata
import warnings

from cryptography.exceptions import InvalidTag

from proxy_workbench.web.api import keys as apikeys
from proxy_workbench.base.storage import backup_guard
from proxy_workbench.base import diagnostics, file_vault
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.sources import catalog as source_catalog


# Separate domain and format version from personal.pwv. Never deserialize a DB.
MAGIC = b'PWBSETTINGS\x01'
HEADER = len(MAGIC) + file_vault.SALT
OVERHEAD = HEADER + file_vault.NONCE + 16
MAX_JSON = 8 * 1024 * 1024
INVALID = 'Expected a supported settings or saved views export without credentials.'
DAMAGED = 'Wrong passphrase or damaged transfer file.'
FORMAT = 'Unsupported or incomplete encrypted transfer file.'
_RESERVED = {'gui-settings.json', gui.VIEWS_FILE, file_vault.FILENAME}
_SECRET_TEXT = re.compile(
    r'\b(?:api[_-]?key|token|password|passwd|secret|authorization|cookie|session|signature)\s*[:=]\s*\S'
    r'|\b(?:bearer|basic|token)\s+\S|(?:^|[\s/])[^\s:/@]+:[^\s/@]+@'
    # Workbench gateway and GUI session tokens use 24 and 32 random bytes.
    r'|(?<![a-z0-9_-])(?:[a-z0-9_-]{32}|[a-z0-9_-]{43})(?![a-z0-9_-])', re.I | re.ASCII)


class TransferError(Exception):
    """Fixed messages only. The CLI must never print any part of the input."""


def _private_text(value):
    # Apply transfer-only restrictions to strings inside embedded JSON too.
    return (apikeys.redact(value) != value or bool(_SECRET_TEXT.search(value))
            or bool(diagnostics.QUERY_SECRET_RE.search(value)))


def _selection(selection):
    # GUI settings also support local extensions. Only the standard selection,
    # set membership and built-in custom source adapters are portable.
    if (selection.keys() != gui.defaults()['source_selection'].keys()
            or type(selection['schema_version']) is not int or selection['schema_version'] != 1
            or type(selection['catalog_revision']) is not int):
        raise ValueError

    def ids(values):
        if not isinstance(values, list) or len(values) > 5000 or any(
                not source_catalog.ID_RE.fullmatch(value) for value in values):
            raise ValueError

    ids(selection['selected_ids'])
    ids(selection['download_disabled_ids'])
    if not isinstance(selection['sets'], list) or not isinstance(selection['custom_sources'], list) or (
            len(selection['custom_sources']) > 5000 or len(selection['specs']) > 5000):
        raise ValueError
    for group in selection['sets']:
        if group.keys() != {'id', 'members'} or not re.fullmatch(r'[a-z0-9][a-z0-9._:-]{2,63}', group['id']):
            raise ValueError
        ids(group['members'])
    for key, spec in selection['specs'].items():
        if not source_catalog.ID_RE.fullmatch(key) or not isinstance(spec, str):
            raise ValueError
        gui.core.source_spec(spec)
    for item in selection['custom_sources']:
        if source_catalog.normalize_custom(item) != item:
            raise ValueError
        adapter = item['adapter']
        kind = adapter['config'].get('legacy_kind', adapter['kind'])
        standard = source_catalog.custom_source(item['url'], kind, allow_unsafe=True)
        # Flat legacy lists retain a protocol even when their saved URL omits it.
        legacy = source_catalog._custom_record(item['id'], kind + ' ' + item['url'])
        if adapter not in (standard['adapter'], legacy['adapter']):
            raise ValueError


def _validated(raw):
    """Run the same previews in a new empty workspace, without a server or apply."""
    if not 0 < len(raw) <= MAX_JSON:
        raise TransferError(INVALID)
    try:
        document = json.loads(raw.decode('utf-8'), object_pairs_hook=backup_guard.unique_members)
        if not isinstance(document, dict):
            raise ValueError
        encoded = json.dumps(document, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
        if len(encoded) > MAX_JSON or backup_guard.contains_credential(document, extra_check=_private_text):
            raise ValueError
        with tempfile.TemporaryDirectory() as work, closing(gui.App(Path(work))) as app:
            if document.get('kind') == gui.VIEWS_KIND:
                # The results filter only uses the first 100 characters. Avoid
                # carrying hidden suffixes through the otherwise valid preview.
                for view in document['views']:
                    if view['name'] != view['name'].strip() or len(view['query'].get('q', '')) > 100:
                        raise ValueError
                app.views_import({'document': document})
            else:
                if (document.keys() != gui.defaults().keys() or type(document['settings_version']) is not int
                        or document['settings_version'] != 3):
                    raise ValueError
                _selection(document['source_selection'])
                if (not isinstance(document['sources'], list)
                        or any(not isinstance(spec, str) for spec in document['sources'])
                        or any(target.keys() - set(gui._TARGET_FIELDS) for target in document['targets'])):
                    raise ValueError
                if app.export_settings(document) != document:
                    raise ValueError
                app.settings_import({'settings': document})
        return encoded
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError):
        raise TransferError(INVALID) from None


def _password(*, confirm):
    # getpass would otherwise fall back to echoing input on a broken terminal.
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        password = getpass.getpass('Passphrase: ')
        if not 12 <= len(password) <= 1024 or not password.strip():
            raise TransferError('Use a passphrase of 12 to 1024 characters.')
        if confirm and password != getpass.getpass('Repeat passphrase: '):
            raise TransferError('Passphrases do not match.')
        return password


def _encrypt(raw):
    data = _validated(raw)
    salt = secrets.token_bytes(file_vault.SALT)
    header = MAGIC + salt
    nonce = secrets.token_bytes(file_vault.NONCE)
    cipher = file_vault._cipher(_password(confirm=True), salt)
    return header + nonce + cipher.encrypt(nonce, data, header)


def _decrypt(raw, *, password=None):
    if not raw.startswith(MAGIC) or not OVERHEAD < len(raw) <= MAX_JSON + OVERHEAD:
        raise TransferError(FORMAT)
    header = raw[:HEADER]
    cipher = file_vault._cipher(_password(confirm=False) if password is None else password, header[len(MAGIC):])
    end = HEADER + file_vault.NONCE
    try:
        data = cipher.decrypt(raw[HEADER:end], raw[end:], header)
    except InvalidTag:
        raise TransferError(DAMAGED) from None
    return _validated(data)


_LABEL_ADDRESS = re.compile(
    r'@|//|\\\\|:\S'  # userinfo, links, host:port, login:password and IPv6
    r'|(?:\d{1,3}\.){3}\d{1,3}'
    r'|[\w-]+\.(?:[^\W\d_]{2,}|xn--[a-z0-9-]+)\b', re.I)


def _safe_label(name, password):
    # Labels render as text. Inspect decoded forms without changing the
    # original spelling used for duplicate detection and confirmation.
    secret = unicodedata.normalize('NFKC', password)
    if not name.isprintable() or password in name:
        return False
    for text in backup_guard._layers(unicodedata.normalize('NFKC', name)):
        if text is None or not text.isprintable():
            return False
        text = unicodedata.normalize('NFKC', text).replace('。', '.')
        if secret in text or _private_text(text) or _LABEL_ADDRESS.search(text):
            return False
    return True


def _mergeable(document, password, *, local=False):
    """The direct merge supports labels and portable filters, never free-text searches."""
    if document.get('kind') != gui.VIEWS_KIND or (not local and not document['views']):
        raise TransferError(INVALID)
    for view in document['views']:
        name, query = view['name'], view['query']
        if (not _safe_label(name, password)
                or query.get('q') or query.get('tag')
                or query.get('collection') not in (None, '', gui.schema.PUBLIC_COLLECTION_ID)
                or any(isinstance(v, str) and not v.isprintable() for v in query.values())):
            raise TransferError(INVALID)
    return document


def _apply_views(app, payload, preview):
    """Reserve the standard atomic writer's temp name, cleaning only our own file on failure."""
    confirmed = dict(payload, preview_token=preview['preview_token'])
    if not preview['added']:
        return app.views_import(confirmed, apply=True)
    path = app.views.path
    pending = path.with_name(path.name + '.tmp')
    try:
        fd = os.open(pending, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise TransferError('The destination has an unfinished write. Check the local views.') from None
    try:
        owned = os.fstat(fd)
    finally:
        os.close(fd)
    try:
        return app.views_import(confirmed, apply=True)
    except BaseException:
        try:
            if os.path.samestat(owned, pending.lstat()):
                pending.unlink()
        except FileNotFoundError:
            pass
        raise


def merge_views(app, encrypted, password, *, selected=None, preview_token=None, confirm=False):
    """Preview or confirm a selection against this exact file and destination."""
    if (type(encrypted) is not bytes or type(password) is not str or not password.strip()
            or not 12 <= len(password) <= 1024 or type(confirm) is not bool):
        raise TransferError(INVALID)
    try:
        incoming = _mergeable(json.loads(_decrypt(encrypted, password=password)), password)
        views = incoming['views']
        if selected is None:
            indices = list(range(1, len(views) + 1))
        elif (type(selected) is list and 0 < len(selected) <= len(views)
              and all(type(i) is int and 1 <= i <= len(views) for i in selected)
              and len(set(selected)) == len(selected)):
            indices = sorted(selected)
        else:
            raise TransferError(INVALID)
        chosen = dict(incoming, views=[views[i - 1] for i in indices])
        payload = {'document': chosen}
        with app.views.lock:
            path = app.views.path
            if os.path.lexists(path):
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > gui.MAX_BODY:
                    raise TransferError(INVALID)
            # Do not let a corrupt local document silently lose duplicate fields.
            local = app._views_document(strict=True)
            app._view_positions(local['views'])
            preview = app.views_import(payload)
            # The GUI token binds the normalized selection and current views.
            # Also bind the original ciphertext and one-based source positions.
            context = json.dumps(['merge-views/v1', hashlib.sha256(encrypted).hexdigest(),
                                  indices, preview['preview_token']]).encode('ascii')
            token = hmac.digest(app.settings_import_key, context, 'sha256').hex()
            if confirm:
                if (type(preview_token) is not str or not preview_token.isascii()
                        or not hmac.compare_digest(token, preview_token)):
                    raise gui.ViewsImportChanged()
                return _apply_views(app, payload, preview)
            entries = [dict(index=i, name=item['name'], final_name=item['final_name'], action=item['action'])
                       for i, item in zip(indices, preview['entries'], strict=True)]
            return dict(total=len(views), entries=entries, added=preview['added'],
                        skipped=preview['skipped'], preview_token=token)
    except gui.ViewsImportChanged:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError):
        raise TransferError(INVALID) from None


def _read(path, limit):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise TransferError('Choose a regular input file, not a link.')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise TransferError('Invalid input file or size above the transfer limit.')
        return handle.read(limit + 1)


def _publish(path, content):
    # Link only a complete, flushed file. A concurrent creator always wins.
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.pwb-transfer-', delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(content)
            handle.flush()
            file_vault._durable_file(handle.fileno())
        os.link(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    file_vault._sync_directory(path.parent)


def _merge_files(args):
    if args.local is None or args.local.name.casefold() in _RESERVED:
        raise TransferError('Choose a separate saved views export with --local.')
    selected = None
    if args.select is not None:
        if not re.fullmatch(r'[1-9][0-9]{0,6}(?:,[1-9][0-9]{0,6})*', args.select):
            raise TransferError('Choose one-based view numbers separated by commas.')
        selected = [int(value) for value in args.select.split(',')]
    raw = _read(args.local, MAX_JSON)
    document = json.loads(_validated(raw))
    encrypted = _read(args.input, MAX_JSON + OVERHEAD)
    password = _password(confirm=False)
    with tempfile.TemporaryDirectory() as home, closing(gui.App(Path(home))) as app:
        payload = {'document': _mergeable(document, password, local=True)}
        local = app.views_import(payload)
        app.views_import(dict(payload, preview_token=local['preview_token']), apply=True)
        plan = merge_views(app, encrypted, password, selected=selected)
        print('Existing views kept:', len(document['views']))
        for item in plan['entries']:
            print(item['index'], item['action'], item['name'], '->', item['final_name'])
        if input('Type MERGE to create a new JSON file: ') != 'MERGE':
            raise TransferError('Cancelled. No file was created.')
        if raw != _read(args.local, MAX_JSON) or encrypted != _read(args.input, MAX_JSON + OVERHEAD):
            raise gui.ViewsImportChanged()
        merge_views(app, encrypted, password, selected=selected, confirm=True,
                    preview_token=plan['preview_token'])
        result = _validated(json.dumps(app.export_views(), ensure_ascii=False).encode())
    _publish(args.output, result)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error('Invalid arguments. See --help.')


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.settings_transfer', description=__doc__, allow_abbrev=False)
    parser.add_argument('action', choices=('encrypt', 'decrypt', 'merge-views'))
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--local', type=Path, help='local saved views JSON for merge-views')
    parser.add_argument('--select', help='incoming view numbers for merge-views, e.g. 1,3')
    args = parser.parse_args(argv)
    if args.action != 'merge-views' and (args.local is not None or args.select is not None):
        parser.error('Unexpected merge options')
    try:
        if any(path.name.casefold() in _RESERVED for path in (args.input, args.output)):
            raise TransferError('Choose separate export files outside the application data directory.')
        if os.path.lexists(args.output):
            raise FileExistsError
        if args.action == 'merge-views':
            _merge_files(args)
            print('Merged views JSON created. Review it in the import preview.')
            return 0
        encrypt = args.action == 'encrypt'
        raw = _read(args.input, MAX_JSON if encrypt else MAX_JSON + OVERHEAD)
        _publish(args.output, _encrypt(raw) if encrypt else _decrypt(raw))
    except TransferError as exc:
        print(str(exc), file=sys.stderr)
    except gui.ViewsImportChanged:
        print('Views changed. Run the preview again.', file=sys.stderr)
    except FileExistsError:
        print('Output already exists. Choose a new name.', file=sys.stderr)
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        print('Cancelled. Use a terminal with hidden input.', file=sys.stderr)
    except (OSError, UnicodeError):
        print('Transfer failed. Check file access and hard link support.', file=sys.stderr)
    else:
        print('Encrypted export created.' if encrypt else 'JSON export created. Review it in the import preview.')
        return 0
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
