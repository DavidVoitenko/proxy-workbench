"""Check both saved static files of your own site through your private addresses."""
from __future__ import annotations

import asyncio
from contextlib import closing
import json
import sqlite3
import sys
import threading
from urllib.parse import urlsplit

import httpx

from . import browser_check, integrity, personal, personal_check, personal_profiles
from . import proxytool, reference_pack, reference_store, secrets
from .reference_store import ReferenceError


def _parser():
    parser = reference_store._Parser(prog='python -m proxy_workbench.integrity_pair',
                                     description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, help='Local directory containing the saved defaults')
    parser.add_argument('--input', required=True, help='Your private proxy URLs, one per line')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--manifest', help='Two-entry reference-pack manifest (.txt and .js URLs)')
    source.add_argument('--origin', help='Your HTTP(S) origin for --text and --js')
    parser.add_argument('--text', help='Exact saved text path, e.g. /status.txt')
    parser.add_argument('--js', help='Exact saved JavaScript path, e.g. /assets/current.js')
    parser.add_argument('--confirm-owner', required=True, help='Repeat the exact hostname you operate')
    parser.add_argument('--matched-only', action='store_true', help='Print only the JSON list of matching line numbers')
    return parser


def _urls(args):
    if args.manifest is not None:
        if args.text is not None or args.js is not None:
            raise ReferenceError('invalid_arguments')
        _, entries = reference_pack._manifest(reference_pack._local(args.manifest))
        urls = [entry['url'] for entry in entries]
        if len(urls) != 2 or not all(isinstance(url, str) for url in urls):
            raise ReferenceError('invalid_pair')
        text, js = urls
        if text.lower().endswith('.js'):
            text, js = js, text
        if not text.lower().endswith('.txt'):
            raise ReferenceError('invalid_pair')
    else:
        if not args.text or not args.js:
            raise ReferenceError('invalid_arguments')
        if reference_store._split(args.origin)[1] not in ('', '/'):
            raise ReferenceError('invalid_origin')
        for path in (args.text, args.js):
            reference_store._path_key(path)
        text, js = (args.origin.rstrip('/') + path for path in (args.text, args.js))
    if text.lower().endswith('.js') or not js.lower().endswith('.js'):
        raise ReferenceError('invalid_pair')
    return text, js


def _profiles(data, args):
    try:
        urls = _urls(args)
        targets = [reference_store._split(url) for url in urls]
        origin = targets[0][0]
        if targets[1][0] != origin:
            raise ReferenceError('other_origin')
        keys = [reference_store._path_key(path) for _, path in targets]
        browser_check.validate_ownership(urlsplit(urls[0]).hostname, args.confirm_owner)
    except ReferenceError:
        raise
    except browser_check.BrowserCheckError as exc:
        raise ReferenceError(exc.code) from None
    except ValueError:
        raise ReferenceError('invalid_pair') from None
    # A single read binds both profiles, even if a pack is replaced mid-run.
    revision, refs = reference_store._load(reference_store._location(data, origin))
    if not all(key in refs for key in keys):
        raise ReferenceError('missing_reference')
    configs = []
    for url, key in zip(urls, keys):
        _, config, _ = personal_profiles.validate(dict(target=url, reference=refs[key]))
        configs.append(config)
    return revision, configs


def _addresses(path):
    try:
        raw = integrity.read_reference(path, personal.MAX_INPUT, stable=True).decode('utf-8-sig')
        lines = raw.replace('\r\n', '\n').replace('\r', '\n').split('\n', personal.MAX_ROWS + 1)
        if not lines[-1]:
            lines.pop()
        if not lines or len(lines) > personal.MAX_ROWS:
            raise ValueError
        entries = [personal.parse_entry(line) for line in lines]
        if len({item.key for item in entries}) != len(entries):
            raise ValueError
        return entries
    except (ValueError, personal.PersonalError):
        raise ReferenceError('invalid_input') from None


async def _check(store, access, endpoint, config, limiter, rules):
    if limiter.backoff:
        return 'unverified'
    try:
        result = await personal_check.check_one(store, access, endpoint, config, limiter, rules)
    except (OSError, httpx.TransportError):
        return 'unverified'
    # A verification form can have a complete HTTP 200 body. A blocked
    # service still supplies no usable measurement of the requested file.
    state = getattr(result, 'reference_status', None)
    return state if result[0] == 'passed' and state in ('matched', 'changed') else 'unverified'


async def _measure(store, jobs, configs, rules):
    # Both GETs share the same pacing, service pause and pending DNS lookup.
    combined = dict(configs[0], targets=[config['targets'][0] for config in configs])
    items = [dict(proxy=endpoint.canonical) for endpoint, _ in jobs for _ in configs]
    limiter = personal._PrivateCheckRun(personal.CHECK_RATE, combined, threading.Event(), items)
    rows = []
    for line, (endpoint, access) in enumerate(jobs, 1):
        text, js = await asyncio.gather(*(
            _check(store, access, endpoint, config, limiter, rules) for config in configs))
        state = ('changed' if 'changed' in (text, js) else
                 'matched' if text == js == 'matched' else 'unverified')
        rows.append(dict(line=line, text=text, js=js, state=state))
    return rows, limiter.backoff.get('stop_reason')


def _run(args):
    data = reference_pack._local(args.data)
    revision, configs = _profiles(data, args)
    entries = _addresses(reference_pack._local(args.input))
    rules = proxytool.load_local_denylist(data)
    if rules.error:
        raise ReferenceError('invalid_denylist')
    # Never open Desktop's address index or write observations to its history.
    with closing(personal._connect(':memory:')) as conn, closing(secrets.SessionVault()) as vault:
        store = secrets.AccessStore(conn, vault)
        ids, _ = personal._import_endpoints(store, entries)
        jobs = [(item.endpoint, store.create(ids[item.endpoint.canonical], item.endpoint.scheme,
                                             username=item.username, password=item.password)) for item in entries]
        rows, stop = asyncio.run(_measure(store, jobs, configs, rules))
    return dict(revision=revision, rows=rows, stop_reason=stop,
                matched_lines=[row['line'] for row in rows if row['state'] == 'matched'])


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        report = _run(args)
    except (ValueError, OSError, sqlite3.Error, personal.PersonalError, secrets.SecretError,
            proxytool.WorkbenchError) as exc:
        code = str(exc) if isinstance(exc, ReferenceError) else 'unavailable'
        print(json.dumps(dict(error=code)), file=sys.stderr)
        return integrity.EXIT_ERROR
    print(json.dumps(report['matched_lines'] if args.matched_only else report))
    if any(row['state'] == 'changed' for row in report['rows']):
        return integrity.EXIT_DIFFERENCE
    if len(report['matched_lines']) != len(report['rows']):
        return integrity.EXIT_INSUFFICIENT
    return integrity.EXIT_CONSISTENT


if __name__ == '__main__':
    raise SystemExit(main())
