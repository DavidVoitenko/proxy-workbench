"""Offline validation and conversion of user-supplied public source declarations."""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import stat
import tempfile

from .paths import snapshot_time_ns
from . import issue_report, proxytool, source_catalog


MAX_BYTES = 256 * 1024
MAX_SOURCES = 256
SCHEMA_VERSION = 1


class BundleError(ValueError):
    """Diagnostics contain only fixed text and one-based source positions."""


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise BundleError('Duplicate JSON key.')
    return result


def _source(row, position):
    if not isinstance(row, dict) or set(row) != {'kind', 'url'}:
        raise BundleError(f'Source {position} requires exactly kind and url.')
    kind, url = row['kind'], row['url']
    if kind not in source_catalog.USER_SOURCE_FORMATS:
        raise BundleError(f'Unsupported format at source {position}.')
    try:
        # The public suggestion flow already rejects credentials, queries,
        # metadata hosts, private literals and nonstandard IPv4 spellings.
        if not isinstance(url, str) or not url.isascii():
            raise ValueError
        key = issue_report._proposal_key(url)
        _, host, _, path = key
        if not re.fullmatch(r'/[A-Za-z0-9._~/-]*', path) or '//' in path or {'.', '..'} & set(path.split('/')):
            raise ValueError
        if ':' in host:
            if ipaddress.IPv6Address(host).ipv4_mapped is not None:
                raise ValueError
        else:
            # Only IPv6 literals may use brackets. Reject malformed numeric
            # hosts even where the platform's inet_aton fails to parse them.
            if '[' in url or ']' in url or host.endswith(('.localdomain', '.corp', '.home', '.private')):
                raise ValueError
            if not host.rsplit('.', 1)[-1][0].isalpha():
                ipaddress.IPv4Address(host)
        descriptor = source_catalog.custom_source(url, kind)
        # custom_source stores both HTTP list kinds as bare URLs. A flat file
        # needs an explicit https prefix to preserve the chosen kind.
        spec = 'https ' + url if kind == 'https' else descriptor['spec']
        if proxytool.source_spec(spec) != (kind, url):
            raise ValueError
    except ValueError:
        raise BundleError(f'Invalid public URL at source {position}.') from None
    return key, spec


def parse_bundle(raw: bytes):
    """Validate the entire document before releasing any specs to a caller."""
    if len(raw) > MAX_BYTES:
        raise BundleError(f'Bundle exceeds {MAX_BYTES} bytes.')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object)
    except BundleError:
        raise
    except (ValueError, RecursionError):
        raise BundleError('Expected a UTF-8 JSON document.') from None
    if not isinstance(data, dict) or set(data) != {'schema_version', 'sources'}:
        raise BundleError('Expected exactly schema_version and sources.')
    if type(data['schema_version']) is not int or data['schema_version'] != SCHEMA_VERSION:
        raise BundleError('Unsupported schema version.')
    rows = data['sources']
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_SOURCES:
        raise BundleError(f'Expected 1 to {MAX_SOURCES} source declarations.')
    seen, specs = {}, []
    for position, row in enumerate(rows, 1):
        key, spec = _source(row, position)
        if key in seen:
            if seen[key] != row['kind']:
                raise BundleError(f'Conflicting formats at source {position}.')
            continue
        seen[key] = row['kind']
        specs.append(spec)
    return specs, len(rows) - len(specs)


def _local_path(value):
    if value.startswith(('//', '\\\\')) or '://' in value:
        raise BundleError('Expected a local file.')
    return Path(value)


def _write_new(path, specs):
    # Publish a complete file exclusively. A competing writer, symlink or an
    # existing file at the requested destination cannot be overwritten.
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        staged = Path(directory) / 'sources.json'
        staged.write_text(json.dumps(specs, indent=2) + '\n', encoding='utf-8')
        os.link(staged, path)


def load_bundle(value, *, options=None):
    """Check the same regular file before and after the bounded read."""
    if value == '@signed':
        from . import asset_catalog_bundles
        try:
            return parse_bundle(asset_catalog_bundles.read('source_bundle', options))
        except asset_catalog_bundles.VpnError as exc:
            raise BundleError(exc.code) from None
    path = _local_path(os.fspath(value))
    try:
        before = os.lstat(path)
        if not stat.S_ISREG(before.st_mode):
            raise BundleError('Expected a regular local bundle file.')
        if before.st_size > MAX_BYTES:
            raise BundleError(f'Bundle exceeds {MAX_BYTES} bytes.')
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
        with os.fdopen(os.open(path, flags), 'rb') as handle:
            opened = os.fstat(handle.fileno())
            if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
                raise BundleError('Source bundle changed.')
            data = handle.read(MAX_BYTES + 1)
            for info in (os.fstat(handle.fileno()), os.lstat(path)):
                if (not os.path.samestat(before, info) or len(data) != info.st_size
                        or before.st_size != info.st_size or before.st_mtime_ns != info.st_mtime_ns
                        or snapshot_time_ns(before) != snapshot_time_ns(info)):
                    raise BundleError('Source bundle changed.')
    except OSError:
        raise BundleError('Cannot read the local source bundle.') from None
    return parse_bundle(data)


def _parser():
    parser = argparse.ArgumentParser(prog='python -m proxy_workbench.source_bundle',
                                     description='Inspect local source bundles without fetching any URL.')
    commands = parser.add_subparsers(dest='command', required=True)
    for name, help_text in [('check', 'validate the whole bundle'), ('preview', 'show formats and hosts'),
                            ('convert', 'create a new flat JSON file for --sources')]:
        command = commands.add_parser(name, help=help_text)
        command.add_argument('bundle', help='local UTF-8 JSON bundle or @signed')
        command.add_argument('--data', type=Path, help='Workbench data folder for @signed')
        if name == 'convert':
            command.add_argument('--output', required=True, help='new local file')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.data is not None and args.bundle != '@signed':
            raise BundleError('--data requires @signed.')
        specs, duplicates = load_bundle(args.bundle, options=args)
        summary = dict(unique=len(specs), duplicates=duplicates)
        if args.command == 'preview':
            summary['sources'] = [dict(kind=kind, host=issue_report._proposal_key(url)[1])
                                  for kind, url in map(proxytool.source_spec, specs)]
        elif args.command == 'convert':
            _write_new(_local_path(args.output), specs)
    except BundleError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except FileExistsError:
        print('Output already exists.', file=sys.stderr)
        return 2
    except OSError:
        print('Cannot read the bundle or create the output file.', file=sys.stderr)
        return 2
    print(json.dumps(summary))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
