"""Opt-in retrieval of one published domain list, never a user-provided URL."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import time

from . import domain_blocklist as lists
from proxy_workbench.base.local_files import publish_private_file


PRESETS = {
    'adguard': ('AdGuard DNS filter', 1),
    'lite': ('1Hosts (Lite)', 24),
    'unified': ("Steven Black's List", 33),
}


def catalog():
    return {key: {'name': name, 'url': 'https://adguardteam.github.io/HostlistsRegistry/assets/'
                                         f'filter_{number}.txt'}
            for key, (name, number) in PRESETS.items()}


def _get(url):
    import httpx
    end = time.monotonic() + 30
    try:
        # Never pass client credentials, cookies, proxy settings or private list
        # information. The vendor may see the address of the requesting computer.
        with httpx.stream('GET', url, follow_redirects=False, trust_env=False,
                          timeout=8, headers={'Accept-Encoding': 'identity', 'Accept': 'text/plain'}) as reply:
            if (reply.status_code != 200 or 'content-range' in reply.headers
                    or reply.headers.get('content-encoding', 'identity').lower() != 'identity'
                    or reply.headers.get('content-type', '').partition(';')[0].strip().lower() != 'text/plain'):
                raise lists.BlocklistError('preset_unavailable')
            length = reply.headers.get('content-length')
            if length is not None and (not length.isdecimal() or int(length) > lists.MAX_SOURCE_BYTES):
                raise lists.BlocklistError('file_too_large')
            raw = bytearray()
            for chunk in reply.iter_raw():
                if time.monotonic() > end:
                    raise lists.BlocklistError('preset_timeout')
                if len(raw) + len(chunk) > lists.MAX_SOURCE_BYTES:
                    raise lists.BlocklistError('file_too_large')
                raw.extend(chunk)
            if not raw or length is not None and len(raw) != int(length):
                raise lists.BlocklistError('preset_unavailable')
            return bytes(raw)
    except lists.BlocklistError:
        raise
    except (httpx.HTTPError, OSError, ValueError, OverflowError):
        raise lists.BlocklistError('preset_unavailable') from None


def prepare(args):
    if not args.download:
        if args.name or args.output or args.confirm_sha256 or args.except_file:
            raise lists.BlocklistError('explicit_download_required')
        return dict(presets=catalog(), downloaded=False, written=False)
    if args.name not in PRESETS or (args.output is None) != (args.confirm_sha256 is None):
        raise lists.BlocklistError('invalid_arguments')
    if args.confirm_sha256 is not None and not re.fullmatch('[a-f0-9]{64}', args.confirm_sha256):
        raise lists.BlocklistError('invalid_digest')
    if len(args.except_file or ()) >= lists.MAX_SOURCES:
        raise lists.BlocklistError('invalid_sources')
    exceptions = [lists._read_text(path, lists.MAX_SOURCE_BYTES) for path in (args.except_file or ())]
    raw = _get(catalog()[args.name]['url'])
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeError:
        raise lists.BlocklistError('invalid_file') from None
    blocklist, report = lists.compile_texts([text], exceptions)
    if not len(blocklist):
        raise lists.BlocklistError('empty_list')
    snapshot = (json.dumps(blocklist.document(), sort_keys=True, separators=(',', ':'), ensure_ascii=True)
                + '\n').encode('ascii')
    if len(snapshot) > lists.MAX_DOCUMENT_BYTES:
        raise lists.BlocklistError('file_too_large')
    digest = hashlib.sha256(snapshot).hexdigest()
    result = dict(name=args.name, source_sha256=hashlib.sha256(raw).hexdigest(), sha256=digest,
                  written=False, downloaded=True, sample=blocklist.patterns()[:10], report=report)
    if args.output is not None:
        if not hmac.compare_digest(args.confirm_sha256, digest):
            raise lists.BlocklistError('preview_changed')
        try:
            publish_private_file(args.output, snapshot)
        except ValueError:
            raise lists.BlocklistError('invalid_output') from None
        result.update(written=True)
    return result


def adguard_text(blocklist):
    """Emit only blocking rules. A global DNS exception could undo unrelated protections."""
    if not len(blocklist):
        raise lists.BlocklistError('empty_list')
    if blocklist.exceptions():
        raise lists.BlocklistError('exception_inside_subdomain_block')
    rules = []
    for pattern in blocklist.patterns():
        # A plain rule matches exactly. A prefix wildcard requires a label
        # before the dot, preserving the separate decision for the apex.
        rules.append('|' + pattern + '|' if pattern.startswith('*.') else pattern)
    return '\n'.join(rules) + '\n'


def export(blocklist, path):
    raw = adguard_text(blocklist).encode('ascii')
    try:
        publish_private_file(path, raw)
    except ValueError:
        raise lists.BlocklistError('invalid_output') from None
    return dict(written=True, rules=len(blocklist), sha256=hashlib.sha256(raw).hexdigest())
