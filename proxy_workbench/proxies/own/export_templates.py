"""One-line personal TXT exports. Only field names and separators are portable."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import unicodedata
from urllib.parse import quote

from .desk import PersonalError


_CHANGE_URL = '{change_url}'
_FIELDS = {'{scheme}', '{host}', '{port}', '{username}', '{password}', '{country}', '{note}', _CHANGE_URL}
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
        self.needs_local_link = _CHANGE_URL in names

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
        def render_parts(parts):
            return ''.join(_encode(values[part]) if part in _ENCODED else values.get(part, part)
                           for part in parts)

        if self.needs_local_link:
            # Keep provider URLs out of the service, database, library and
            # template files. Bind the two fragments to this exact record.
            boundary = self.parts.index(_CHANGE_URL)
            return dict(id=item['id'], revision=item['revision'], storage=item['storage'],
                        before=render_parts(self.parts[:boundary]), after=render_parts(self.parts[boundary + 1:]))
        return render_parts(self.parts)


_LIBRARY_LIMIT = 32
_LIBRARY_BYTES = 8192


def _unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


def _read_bounded(path, limit):
    """Bytes of a regular, non-symlink file of at most ``limit`` bytes."""
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        raise ValueError
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError
    return raw


def _read_library(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return []
    raw = _read_bounded(path, _LIBRARY_BYTES)
    return _library_entries(json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_keys))


def _library_entries(data):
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


# Moving the user's own patterns between installations. A transfer file is the
# library format itself; ``proxy-template.json`` is also accepted on import.
# Neither format can carry an address, login, password, note or record.
_LIBRARY_NAME = 'export-templates.json'
_SHARE_BYTES = 1024


def _transfer_entries(raw):
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_keys)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise PersonalError('invalid_transfer') from None
    if type(data) is dict and set(data) == {'version', 'template'}:
        # The single-pattern share file: literal ASCII, no escapes, 1 KiB.
        if (len(raw) > _SHARE_BYTES or not raw.isascii() or b'\\' in raw
                or type(data['version']) is not int or data['version'] != 1):
            raise PersonalError('invalid_transfer')
        ExportTemplate(data['template'])
        return [data['template']]
    if type(data) is dict and not set(data) <= {'version', 'templates', 'template'}:
        # Anything beyond the patterns (hosts, logins, passwords, rows ...).
        raise PersonalError('unexpected_fields')
    try:
        return _library_entries(data)
    except (ValueError, PersonalError):
        raise PersonalError('invalid_transfer') from None


def read_transfer(source):
    """Validated patterns of a transfer file. Raises PersonalError with a code."""
    try:
        raw = _read_bounded(Path(source), _LIBRARY_BYTES)
    except FileNotFoundError:
        raise PersonalError('source_missing') from None
    except (OSError, ValueError):
        raise PersonalError('invalid_transfer') from None
    return _transfer_entries(raw)


def _library_path(directory):
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise PersonalError('data_missing')
    return directory / _LIBRARY_NAME


def _load(path):
    try:
        return _read_library(path)
    except (OSError, ValueError, RecursionError, PersonalError):
        raise PersonalError('template_storage') from None


def plan_import(existing, incoming):
    """Pure conflict check: new patterns in order, exact duplicates skipped."""
    added = [entry for entry in incoming if entry not in existing]
    duplicates = [entry for entry in incoming if entry in existing]
    total = len(existing) + len(added)
    return dict(added=added, duplicates=duplicates, library_count=total, limit=_LIBRARY_LIMIT,
                conflict='template_limit' if total > _LIBRARY_LIMIT else None)


def import_templates(directory, source, *, dry_run=False):
    """Add a transfer file's patterns to the library, all or nothing.

    The preview performs every check and never writes. Run it while the app is
    closed, or at least idle: a library changed meanwhile is left untouched.
    """
    incoming = read_transfer(source)
    path = _library_path(directory)
    existing = _load(path)
    plan = plan_import(existing, incoming)
    plan.update(action='import', dry_run=bool(dry_run), written=False)
    if plan['conflict'] or dry_run or not plan['added']:
        return plan
    if _load(path) != existing:
        raise PersonalError('library_changed')
    try:
        _write_library(path, dict(version=1, templates=existing + plan['added']))
    except OSError:
        raise PersonalError('template_storage') from None
    plan['written'] = True
    return plan


def _publish(destination, data, replace):
    # Fresh mode-0600 file beside the destination, then an atomic hard link
    # (never overwrites) or, with ``replace``, an atomic rename.
    try:
        info = destination.lstat()
    except FileNotFoundError:
        info = None
    if info is not None and (not replace or not stat.S_ISREG(info.st_mode)):
        raise PersonalError('destination_exists')
    handle = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=destination.parent,
                                         prefix='.templates-', delete=False)
    try:
        with handle:
            json.dump(data, handle)
            handle.flush()
            os.fsync(handle.fileno())
        if replace:
            os.replace(handle.name, destination)
            return
        try:
            os.link(handle.name, destination)
        except FileExistsError:
            raise PersonalError('destination_exists') from None
        except OSError:
            # File systems without hard links: re-check, then rename.
            if os.path.lexists(destination):
                raise PersonalError('destination_exists') from None
            os.replace(handle.name, destination)
    finally:
        Path(handle.name).unlink(missing_ok=True)


def export_templates(directory, destination, *, dry_run=False, replace=False):
    """Write only the saved patterns, in the library format, to a new file."""
    entries = _load(_library_path(directory))
    destination = Path(destination)
    result = dict(action='export', dry_run=bool(dry_run), written=False,
                  templates=list(entries), library_count=len(entries), limit=_LIBRARY_LIMIT)
    if not destination.parent.is_dir():
        raise PersonalError('destination_missing')
    try:
        info = destination.lstat()
    except FileNotFoundError:
        info = None
    if info is not None and (not replace or not stat.S_ISREG(info.st_mode)):
        raise PersonalError('destination_exists')
    if dry_run:
        return result
    try:
        _publish(destination, dict(version=1, templates=entries), replace)
    except OSError:
        raise PersonalError('write_failed') from None
    result['written'] = True
    return result


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo values that could be paths.
        self.exit(2, '{"error": "invalid_arguments"}\n')


def _parser():
    parser = _Parser(prog='python -m proxy_workbench.export_templates', allow_abbrev=False,
                     description='Copy saved export templates (patterns only) between your installations.')
    commands = parser.add_subparsers(dest='command', required=True, parser_class=_Parser)
    out = commands.add_parser('export', allow_abbrev=False, help='write the saved patterns to a new file')
    out.add_argument('--output', required=True, type=Path, metavar='FILE')
    out.add_argument('--replace', action='store_true', help='atomically replace an existing regular file')
    take = commands.add_parser('import', allow_abbrev=False, help='add patterns from a transfer file')
    take.add_argument('--input', required=True, type=Path, metavar='FILE')
    for command in (out, take):
        command.add_argument('--data', type=Path, help='Workbench data directory (default: the usual one)')
        command.add_argument('--dry-run', action='store_true', help='check and preview without writing')
    return parser


_EXIT = {'write_failed': 1, 'template_storage': 1, 'library_changed': 1}


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return stop.code
    if args.data is None:
        from proxy_workbench.base.paths import default_data
        args.data = default_data()
    try:
        if args.command == 'export':
            result = export_templates(args.data, args.output, dry_run=args.dry_run, replace=args.replace)
        else:
            result = import_templates(args.data, args.input, dry_run=args.dry_run)
    except PersonalError as error:
        code = str(error.code)
        sys.stderr.write(json.dumps({'error': code}) + '\n')
        return _EXIT.get(code, 2)
    except KeyboardInterrupt:
        return 130
    sys.stdout.write(json.dumps(result, ensure_ascii=True) + '\n')
    sys.stdout.flush()
    return 3 if result.get('conflict') else 0


if __name__ == '__main__':
    sys.exit(main())
