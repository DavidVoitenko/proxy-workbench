"""Encrypt or decrypt one portable Workbench export, without applying it."""
from __future__ import annotations

import argparse
from contextlib import closing
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
from urllib.parse import unquote
import warnings

from cryptography.exceptions import InvalidTag

from . import apikeys, backup_guard, diagnostics, file_vault, gui, source_catalog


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


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _safe_strings(value):
    if isinstance(value, dict):
        return all(_safe_strings(k) and _safe_strings(v) for k, v in value.items())
    if isinstance(value, list):
        return all(map(_safe_strings, value))
    if not isinstance(value, str):
        return True
    decoded = unquote(value)
    return (apikeys.redact(decoded) == decoded and not _SECRET_TEXT.search(decoded)
            and not diagnostics.QUERY_SECRET_RE.search(decoded) and not backup_guard.contains_credential(decoded))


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
        document = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
        if not isinstance(document, dict):
            raise ValueError
        encoded = json.dumps(document, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
        if len(encoded) > MAX_JSON or backup_guard.contains_credential(document) or not _safe_strings(document):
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


def _decrypt(raw):
    if not raw.startswith(MAGIC) or not OVERHEAD < len(raw) <= MAX_JSON + OVERHEAD:
        raise TransferError(FORMAT)
    header = raw[:HEADER]
    cipher = file_vault._cipher(_password(confirm=False), header[len(MAGIC):])
    end = HEADER + file_vault.NONCE
    try:
        data = cipher.decrypt(raw[HEADER:end], raw[end:], header)
    except InvalidTag:
        raise TransferError(DAMAGED) from None
    return _validated(data)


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


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m proxy_workbench.settings_transfer', description=__doc__)
    parser.add_argument('action', choices=('encrypt', 'decrypt'))
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    try:
        if any(path.name.casefold() in _RESERVED for path in (args.input, args.output)):
            raise TransferError('Choose separate export files outside the application data directory.')
        if os.path.lexists(args.output):
            raise FileExistsError
        encrypt = args.action == 'encrypt'
        raw = _read(args.input, MAX_JSON if encrypt else MAX_JSON + OVERHEAD)
        _publish(args.output, _encrypt(raw) if encrypt else _decrypt(raw))
    except TransferError as exc:
        print(str(exc), file=sys.stderr)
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
