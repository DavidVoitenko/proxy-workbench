"""One-line personal TXT exports. Only field names and separators are portable."""
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import unicodedata
from urllib.parse import quote

from .personal import PersonalError


_FIELDS = {'{scheme}', '{host}', '{port}', '{username}', '{password}', '{country}', '{note}'}
_CREDENTIALS = {'{username}', '{password}'}
_ENCODED = _CREDENTIALS | {'{country}', '{note}'}


def _encode(value):
    if not isinstance(value, str) or any(unicodedata.category(char) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'}
                                         for char in value):
        raise PersonalError('invalid_record')
    # Also escape a leading minus (the only formula prefix left by quote).
    encoded = quote(value, safe='')
    return '%2D' + encoded[1:] if encoded.startswith('-') else encoded


class ExportTemplate:
    """Parse once per batch. No free text, format specs or attribute lookup."""

    def __init__(self, source):
        if not isinstance(source, str) or len(source) > 128:
            raise PersonalError('invalid_template')
        self.parts = re.split(r'([ :/@,;|]+)', source)
        fields = self.parts[::2]
        names = set(fields)
        if not names <= _FIELDS or len(names) != len(fields):
            raise PersonalError('invalid_template')
        self.needs_credentials = bool(names & _CREDENTIALS)

    def render(self, endpoint, item, resolved=None):
        # A scoped IPv6 zone can contain arbitrary text even after normalization.
        if '{host}' in self.parts and '%' in endpoint.host:
            raise PersonalError('invalid_record')
        values = {
            '{scheme}': endpoint.scheme,
            '{host}': f'[{endpoint.host}]' if endpoint.ip_version == 6 else endpoint.host,
            '{port}': str(endpoint.port),
            '{country}': item.get('country') or '',
            '{note}': item.get('note') or '',
            '{username}': resolved.username if resolved else '',
            '{password}': resolved.password if resolved else '',
        }
        # The endpoint has already passed the shared canonicalizer. Keep the
        # brackets and colons in IPv6 hosts so URL templates remain usable.
        return ''.join(_encode(values[part]) if part in _ENCODED else values.get(part, part)
                       for part in self.parts)


_LIBRARY_LIMIT = 32
_LIBRARY_BYTES = 8192


def _unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


def _read_library(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return []
    if not stat.S_ISREG(info.st_mode) or info.st_size > _LIBRARY_BYTES:
        raise ValueError
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError
        raw = stream.read(_LIBRARY_BYTES + 1)
    if len(raw) > _LIBRARY_BYTES:
        raise ValueError
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_keys)
    if (type(data) is not dict or set(data) != {'version', 'templates'}
            or type(data['version']) is not int or data['version'] != 1):
        raise ValueError
    entries = data['templates']
    if type(entries) is not list or len(entries) > _LIBRARY_LIMIT:
        raise ValueError
    for entry in entries:
        ExportTemplate(entry)
    if len(set(entries)) != len(entries):
        raise ValueError
    return entries


def _write_library(path, data):
    # A fresh mode-0600 file beside the destination, never a predictable .tmp.
    handle = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, prefix='.templates-', delete=False)
    try:
        with handle:
            json.dump(data, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(handle.name, path)
    except BaseException:
        Path(handle.name).unlink(missing_ok=True)
        raise


def library(directory, body):
    """The desk lock covers each read/modify/write. No record or vault access."""
    action = body.get('action')
    if body:
        if set(body) != {'action', 'template'} or action not in ('add', 'remove'):
            raise PersonalError('invalid_request')
        ExportTemplate(body['template'])
    path = directory / 'export-templates.json'
    try:
        entries = _read_library(path)
    except (OSError, ValueError, RecursionError, PersonalError):
        raise PersonalError('template_storage') from None
    data = dict(version=1, templates=entries)
    if action == 'add' and body['template'] not in entries:
        if len(entries) >= _LIBRARY_LIMIT:
            raise PersonalError('template_limit')
        entries.append(body['template'])
    elif action == 'remove' and body['template'] in entries:
        entries.remove(body['template'])
    else:
        return data
    try:
        _write_library(path, data)
    except OSError:
        raise PersonalError('template_storage') from None
    return data
