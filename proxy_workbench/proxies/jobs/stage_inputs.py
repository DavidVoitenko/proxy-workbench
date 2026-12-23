"""Prepare credential-free TXT files for a private collection on the loopback API.

Preview is offline. Confirming stages files, never starts a check or edits the collection.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import httpx

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base import local_files as corporate_bundle
from ..checks import engine as proxytool
from . import watch
from proxy_workbench.base.paths import regular_file, unchanged_read
from .watch import WatchError, _require

_SCHEMA = 'workbench-staged-inputs/1'
_MAX_PARTS = 128
_MAX_LINE = 4096
_SHA = re.compile('[0-9a-f]{64}')
_JOB = re.compile('job-[0-9a-f]{16}')


@dataclass(frozen=True)
class _Part:
    file: int
    position: int
    length: int
    source: str | None
    digest: str
    candidates: int
    size: int
    rows: int

    def summary(self):
        # Compact enough for 128 receipts in the shared 32 KiB file.
        return [self.file, self.position, self.digest, self.candidates, self.size, self.rows]


def _parser():
    parser = watch._Parser(prog='proxy-workbench stage-inputs', description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--input', dest='inputs', metavar='FILE', action='append',
                        help='owned UTF-8 TXT list, repeat in order (at most 128 parts total)')
    source.add_argument('--run-budget', metavar='JOB',
                        help='read one staged run balance from the loopback API without resuming')
    reserve = parser.add_mutually_exclusive_group()
    reserve.add_argument('--retry-parts', type=int, metavar='N',
                         help='plan N retries of the largest canonical part for a future run')
    reserve.add_argument('--retry-bytes', type=int, metavar='N',
                         help='plan exactly N extra collection bytes for a future run')
    parser.add_argument('--collection', required=True, metavar='ID', help='private collection on the local API')
    parser.add_argument('--api-port', type=int, default=8765, help='port on 127.0.0.1 (default 8765)')
    parser.add_argument('--chunk-kib', type=int, default=1024, help='split after 64–2048 KiB at a line end')
    parser.add_argument('--allow-private-endpoints', action='store_true',
                        help='also accept local addresses and hostnames without resolving them')
    parser.add_argument('--confirm', metavar='SHA256', help='approve the complete offline preview')
    parser.add_argument('--resume', metavar='FILE',
                        help='with --confirm, create or reuse the same private checkpoint')
    parser.add_argument('--status', action='store_true',
                        help='with --confirm and --resume, verify progress offline without staging')
    return parser


def _encode(value):
    return json.dumps(value, separators=(',', ':'), sort_keys=True, allow_nan=False).encode('ascii')


def _local(name):
    if os.name == 'nt':
        from proxy_workbench.base.storage.private_windows import _local as windows_path
        _require(windows_path(Path(name).absolute()), 'unsafe_path')
    _require(name != '-', 'unsafe_path')
    return corporate_bundle.local_path(name)


@contextmanager
def _open(path):
    before = path.lstat()
    _require(regular_file(before) and before.st_nlink == 1, 'unsafe_path')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        _require(regular_file(opened) and os.path.samestat(before, opened), 'input_changed')
        yield stream
        _require(unchanged_read(before, opened, os.fstat(stream.fileno()), path.lstat()), 'input_changed')


def _content(raw, first, private):
    """Emit only canonical addresses. Even a comment containing a secret stays offline."""
    try:
        text = raw.decode('utf-8-sig' if first else 'utf-8')
    except UnicodeError:
        raise WatchError('invalid_utf8') from None
    address = proxytool.normalize_custom if private else proxytool.normalize
    rows = {}
    count = 0
    for line in text.split('\n'):
        _require(len(line) <= _MAX_LINE and '\x00' not in line, 'invalid_line')
        line = line.removesuffix('\r')
        _require('\r' not in line, 'invalid_line')
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        value = address(line) if line.isprintable() and '@' not in line else None
        _require(value is not None, 'invalid_endpoint')
        rows[value] = None
        count += 1
    normalized = '\n'.join(rows) + '\n' if rows else ''
    return normalized.encode('utf-8'), len(rows), count


def _plan(options, confirmed=()):
    _require(64 <= options.chunk_kib <= 2048 and 1 <= len(options.inputs) <= _MAX_PARTS, 'invalid_arguments')
    chunk = options.chunk_kib * 1024
    parts, files = [], []
    total = lines = 0
    for number, name in enumerate(options.inputs):
        before = len(parts)
        digest = hashlib.sha256()
        with _open(_local(name)) as stream:
            total += os.fstat(stream.fileno()).st_size
            _require(total <= _MAX_PARTS * (chunk + _MAX_LINE), 'input_too_large')
            while raw := stream.read(chunk):
                start = stream.tell() - len(raw)
                if not raw.endswith(b'\n'):
                    raw += stream.readline(_MAX_LINE + 1)
                digest.update(raw)
                # Only a signed receipt can supply normalized counts and hashes.
                # File hashes still cover every byte, including comment-only chunks.
                cached = confirmed[len(parts)] if len(parts) < len(confirmed) else None
                source = None
                if cached and cached[:2] == [number, start]:
                    normalized, rows, size, available = cached[2:]
                else:
                    data, rows, available = _content(raw, start == 0, options.allow_private_endpoints)
                    if not rows:
                        continue
                    normalized, size = hashlib.sha256(data).hexdigest(), len(data)
                    # Only a part about to be sent needs a separate hash for
                    # the second open. The approval always covers the entire file.
                    if options.confirm and not options.status:
                        source = normalized if data == raw else hashlib.sha256(raw).hexdigest()
                _require(len(parts) < _MAX_PARTS and rows <= 500_000, 'too_many_parts')
                lines += available
                parts.append(_Part(number, start, len(raw), source,
                                   normalized, rows, size, available))
        _require(len(parts) > before, 'empty_input')
        files.append(digest.hexdigest())
    preview = {'collection_id': options.collection, 'api_port': options.api_port, 'chunk_kib': options.chunk_kib,
               'allow_private_endpoints': options.allow_private_endpoints, 'files': len(files), 'source_bytes': total,
               'parts': len(parts), 'rows': lines, 'candidates': sum(p.candidates for p in parts),
               'input_bytes': sum(p.size for p in parts)}
    # Bind the original bytes, file boundaries, order, local destination, policy
    # and normalized bytes. Reparse every part still eligible for transmission.
    material = [_SCHEMA, preview, files, [p.digest for p in parts]]
    preview['approval_sha256'] = hashlib.sha256(_encode(material)).hexdigest()
    if options.confirm is not None:
        _require(options.confirm == preview['approval_sha256'], 'approval_changed')
    if confirmed:
        _require(confirmed == [part.summary() for part in parts[:len(confirmed)]], 'invalid_resume')
    return parts, preview


def _load(options, part):
    with _open(_local(options.inputs[part.file])) as stream:
        stream.seek(part.position)
        raw = stream.read(part.length)
    _require(hashlib.sha256(raw).hexdigest() == part.source, 'input_changed')
    # The reviewed source may already be byte-for-byte canonical. Reuse
    # only the freshly read bytes after checking both digests.
    if part.source == part.digest:
        data = raw
    else:
        data, _, _ = _content(raw, part.position == 0, options.allow_private_endpoints)
        _require(hashlib.sha256(data).hexdigest() == part.digest, 'input_changed')
    return {'content': data.decode('utf-8'), 'stage_for_run': True,
            'allow_private_endpoints': options.allow_private_endpoints}


def _signature(key, state):
    return hmac.new(key.encode(), _SCHEMA.encode() + b'\0' + _encode(state), hashlib.sha256).hexdigest()


def _restore(saved, key, digest):
    if saved is None:
        return {'schema': _SCHEMA, 'approval': digest, 'nonce': secrets.token_hex(16), 'ids': [], 'pending': None}
    state = saved.copy()
    mac = state.pop('mac', None)
    _require(isinstance(mac, str) and _SHA.fullmatch(mac)
             and hmac.compare_digest(mac, _signature(key, state)), 'invalid_resume')
    if 'reserve' in state:
        reserve = state['reserve']
        _require(isinstance(reserve, dict) and set(reserve) in ({'parts'}, {'bytes'})
                 and all(watch._number(n) for n in reserve.values()), 'invalid_resume')
    _require(set(state) - {'confirmed', 'reserve'} == {'schema', 'approval', 'nonce', 'ids', 'pending'}
             and state['schema'] == _SCHEMA and state['approval'] == digest
             and type(state['nonce']) is str and re.fullmatch('[0-9a-f]{32}', state['nonce']), 'invalid_resume')
    ids, pending = state['ids'], state['pending']
    _require(isinstance(ids, list) and len(ids) <= _MAX_PARTS
             and all(type(x) is str and _JOB.fullmatch(x) for x in ids) and len(ids) == len(set(ids)), 'invalid_resume')
    _require(pending is None or (type(pending) is str and _SHA.fullmatch(pending)), 'invalid_resume')
    if 'confirmed' in state:
        summaries = state['confirmed']
        _require(isinstance(summaries, list) and len(summaries) == len(ids), 'invalid_resume')
        for item in summaries:
            _require(isinstance(item, list) and len(item) == 6 and
                     all(type(v) is int and v >= 0 for v in item[:2]) and
                     type(item[2]) is str and _SHA.fullmatch(item[2]) and
                     all(type(v) is int and v > 0 for v in item[3:]) and item[3] <= item[5],
                     'invalid_resume')
    return state


async def _post(client, url, body, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Idempotency-Key'] = token
    payload = _encode(body)
    _require(len(payload) < 8 * 1024 * 1024, 'request_too_large')
    async with client.stream('POST', url, content=payload, headers=headers) as response:
        _require(not response.headers.get('content-encoding') or response.headers['content-encoding'] == 'identity')
        data = bytearray()
        async for block in response.aiter_raw():
            _require(len(data) + len(block) <= 32768)
            data.extend(block)
        if response.status_code == 409 and token:
            error = watch._decode(data).get('error')
            if isinstance(error, dict) and error.get('code') == 'E_CONFLICT_REVISION':
                raise WatchError('preview_expired')
        _require(response.status_code == (202 if token else 200), 'api_http_' + str(response.status_code))
        return watch._decode(data)


def _validate(reply, options, part):
    _require(reply.get('collection_id') == options.collection and reply.get('stage_for_run') is True
             and reply.get('allow_private_endpoints') is options.allow_private_endpoints
             and type(reply.get('input_bytes')) is int and reply['input_bytes'] == part.size)
    counts = reply.get('counts')
    _require(isinstance(counts, dict) and all(type(counts.get(k)) is int and counts[k] == v for k, v in
                                               (('total', part.candidates), ('rejected', 0),
                                                ('duplicate_in_source', 0), ('skipped', 0))))


async def _stage(options, parts, preview, state, save, key):
    url = f'collections/{options.collection}/imports'
    ids = state['ids']

    def checkpoint():
        state['confirmed'] = [part.summary() for part in parts[:len(ids)]]
        save(dict(state, mac=_signature(key, state)))

    async with watch._api_client(options.api_port, key, 55) as client:
        for index in range(len(ids), len(parts)):
            part = parts[index]
            body = _load(options, part)
            token = f"stage-{state['nonce']}-{index}"
            # Preserve the exact request across a lost reply. A service restart
            # invalidates a preview for a *new* write but not a stored receipt.
            if state['pending'] is None:
                review = await _post(client, url + '/preview', body)
                _validate(review, options, part)
                digest = review.get('preview_digest')
                _require(review.get('state') == 'preview' and type(digest) is str and _SHA.fullmatch(digest))
                state['pending'] = digest
                checkpoint()
            try:
                reply = await _post(client, url, dict(body, preview_digest=state['pending']), token)
            except WatchError as exc:
                if str(exc) == 'preview_expired':
                    state['pending'] = None
                    checkpoint()
                raise
            _validate(reply, options, part)
            identifier = reply.get('local_input_id')
            _require(reply.get('state') == 'staged' and type(identifier) is str and _JOB.fullmatch(identifier)
                     and reply.get('job_id') == identifier and identifier not in ids)
            ids.append(identifier)
            state['pending'] = None
            checkpoint()
    return dict(preview, state='staged', local_input_ids=ids)


def _retry_plan(parts, preview, reserve):
    # A local transaction never spans a part. Base the allowance on the
    # canonical bytes the worker will see, including the final newline.
    if reserve is None:
        return
    largest = max(part.size for part in parts)
    extra = reserve['parts'] * largest if 'parts' in reserve else reserve['bytes']
    limit = preview['input_bytes'] + extra
    _require(0 <= extra and limit < 2**53, 'invalid_arguments')
    preview['retry_plan'] = dict(largest_part_bytes=largest, retry_parts=reserve.get('parts'),
                                 reserve_bytes=extra, collect_budget=dict(max_bytes=limit))


def _balance(detail, job, collection):
    """Only combine the public counters from a single job snapshot."""
    _require(detail.get('id') == job and detail.get('kind') == 'run'
             and detail.get('collection_id') == collection and 'staged' in detail, 'job_unavailable')
    counts = watch._counts(detail)
    staged = counts['staged']
    eta = detail.get('eta')
    _require(isinstance(eta, dict) and eta.get('state') == counts['state'])
    forecast = watch._forecast(eta, staged)
    scope, spent = detail.get('scope'), detail.get('collect')
    _require(isinstance(scope, dict) and isinstance(spent, dict)
             and scope.get('collection_id') == collection and isinstance(scope.get('filters'), dict))
    filters = scope['filters']
    budget = filters.get('collect_budget')
    _require(isinstance(budget, dict) and watch._number(filters.get('inputs_total'))
             and filters['inputs_total'] == staged['inputs_total'])
    saved, unread = staged['bytes_saved'], staged['bytes_remaining']
    charged = spent.get('bytes') if spent else 0
    _require(watch._number(charged) and charged >= saved)
    for field in ('inputs_total', 'inputs_done'):
        if field in spent:
            _require(watch._number(spent[field]) and spent[field] == staged[field])
    cap = budget.get('max_bytes')
    left = forecast['staged']['budget_bytes_remaining']
    shortfall = forecast['staged']['budget_shortfall_bytes']
    balance = spent.get('budget_remaining', {})
    _require(isinstance(balance, dict))
    if 'bytes' in balance:
        _require(watch._number(balance['bytes']) and balance['bytes'] == left)
    if 'max_bytes' in budget:
        _require(watch._number(cap) and cap > 0 and left == cap - charged
                 and shortfall == max(0, unread - left))
    else:
        _require(left is None and shortfall is None)
    answer = dict(job_id=job, state=counts['state'], input_bytes=staged['bytes_total'],
                  bytes_saved=saved, bytes_remaining=unread, charged_bytes=charged,
                  extra_charged_bytes=charged - saved, max_bytes=cap, required_max_bytes=charged + unread,
                  budget_bytes_remaining=left, budget_shortfall_bytes=shortfall,
                  reserve_bytes_remaining=None if left is None else max(0, left - unread))
    if counts['state'] == 'paused' and not shortfall:
        answer['resume_request'] = dict(method='POST', path=f'/v1/jobs/{job}/resume', body={})
    return answer


async def _run_budget(options):
    key = watch._api_key()
    async with watch._api_client(options.api_port, key, 0) as client:
        reader = watch._Reader(client, requests=1, budget=watch._BODY, retries=0)
        data, _ = await reader.get('jobs/' + options.run_budget, dict(progress='true', eta='true'))
    return _balance(watch._decode(data), options.run_budget, options.collection)


def prepare(options):
    _require(apiv1.ID_PATTERN.fullmatch(options.collection) and options.collection not in ('.', '..')
             and 1 <= options.api_port <= 65535, 'invalid_arguments')
    reserve = None
    if options.retry_parts is not None:
        reserve = dict(parts=options.retry_parts)
    elif options.retry_bytes is not None:
        reserve = dict(bytes=options.retry_bytes)
    if options.run_budget is not None:
        _require(_JOB.fullmatch(options.run_budget) and reserve is None and not options.status
                 and options.resume is None and options.confirm is None and not options.allow_private_endpoints
                 and options.chunk_kib == 1024, 'invalid_arguments')
        return asyncio.run(_run_budget(options))
    _require((options.confirm is None) == (options.resume is None), 'invalid_arguments')
    if options.confirm is None:
        _require(not options.status, 'invalid_arguments')
        parts, preview = _plan(options)
        _retry_plan(parts, preview, reserve)
        return dict(preview, state='preview')
    key = watch._api_key()
    resume = _local(options.resume)
    reserved = (resume, resume.with_name(resume.name + '.lock'))
    _require(all(_local(name) not in reserved for name in options.inputs), 'invalid_resume')
    with watch._private_file(resume, read_only=options.status) as (saved, save):
        _require(not options.status or saved is not None, 'invalid_resume')
        try:
            state = _restore(saved, key, options.confirm)
        except WatchError:
            # Preserve input/approval diagnostics even with a bad receipt.
            _plan(options)
            raise
        # Older receipts need a full pass. Their next checkpoint adds summaries.
        parts, preview = _plan(options, state.get('confirmed', ()))
        done = len(state['ids'])
        remaining = len(parts) - done
        _require(remaining >= 0 and (remaining > 0 or state['pending'] is None), 'invalid_resume')
        # An allowance is advice for a separate submission. Keep it out
        # of the upload approval and idempotency key, but sign the choice.
        _retry_plan(parts, preview, reserve or state.get('reserve'))
        if reserve is not None and reserve != state.get('reserve'):
            _require(not options.status, 'invalid_arguments')
            state['reserve'] = reserve
            if saved is not None:
                save(dict(state, mac=_signature(key, state)))
        if options.status:
            return dict(preview, state='incomplete' if remaining else 'staged',
                        acknowledged_parts=done, remaining_parts=remaining, pending_reply=state['pending'] is not None)
        if not remaining:
            return dict(preview, state='staged', local_input_ids=state['ids'])
        return asyncio.run(_stage(options, parts, preview, state, save, key))


def main(argv=None):
    try:
        print(json.dumps(prepare(_parser().parse_args(argv)), sort_keys=True))
        return 0
    except WatchError as exc:
        error = str(exc)
    except httpx.HTTPError:
        error = 'api_unavailable'
    except (OSError, ValueError, RuntimeError):
        error = 'file_unavailable'
    except KeyboardInterrupt:
        return 130
    print(json.dumps({'error': error}), file=sys.stderr)
    return 2
