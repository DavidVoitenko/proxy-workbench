"""Reviewed, credential-free import chunks for the local check worker.

Only the import journal can name a file. The request names an import job,
never a directory, filename or provider URL.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import hmac
import io
import json
import os
import re
import stat

from proxy_workbench.web.api import v1 as apiv1
from ..sources import importer
from . import store as jobs

VERIFY_BLOCK_BYTES = 256 * 1024


def authorize(principal, now, *, commit=True):
    if principal.kind != 'api_key':
        raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)
    apiv1.require_permission(principal, 'import.read', now)
    if commit:
        apiv1.require_permission(principal, 'import.commit', now)


def owner(call):
    return hashlib.sha256(call.principal.key_id.encode()).hexdigest()


def require_owner(job, call, now):
    authorize(call.principal, now)
    apiv1.require_permission(call.principal, 'jobs.submit', now)
    if job.scope.filters.get('input_owner') != owner(call):
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)


def private(conn, collection):
    return conn.execute("SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                        (collection,)).fetchone() is not None


@contextmanager
def _directory(data, *, create=False):
    """POSIX directory descriptor. Windows pins names with native handles."""
    if os.name != 'posix' or os.open not in os.supports_dir_fd:
        raise OSError('private file storage unavailable')
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    root = os.open(data, flags)
    try:
        if create:
            try:
                os.mkdir('run-inputs', 0o700, dir_fd=root)
            except FileExistsError:
                pass
        folder = os.open('run-inputs', flags, dir_fd=root)
        try:
            info = os.fstat(folder)
            if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise OSError('private directory required')
            yield folder
        finally:
            os.close(folder)
    finally:
        os.close(root)


def _name(identifier):
    if not isinstance(identifier, str) or not re.fullmatch('job-[0-9a-f]{16}', identifier):
        raise jobs.Validation('invalid local input')
    return identifier + '.txt'


def _write(data, identifier, content):
    if os.name == 'nt':
        from proxy_workbench.base.storage import private_windows as private_storage_windows
        private_storage_windows.run_input(data, _name(identifier), len(content), content=content)
        return
    with _directory(data, create=True) as folder:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(_name(identifier), flags, 0o600, dir_fd=folder), 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fchmod(stream.fileno(), 0o400)
            os.fsync(stream.fileno())
        os.fsync(folder)


def prepare(service, workbench, call, plan, *, commit):
    authorize(call.principal, service.clock(), commit=commit)
    if not private(workbench.conn, plan.collection_id):
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
    if plan.format != 'txt' or plan.mode != 'merge' or call.body.get('allow_partial') or 'mapping' in call.body:
        raise apiv1.field_error('stage_for_run', 'use complete TXT chunks in merge mode')
    keep = plan.keep
    if plan.partial or not keep or len(keep) > 500_000:
        raise apiv1.field_error('content', 'supply 1 to 500000 valid credential-free addresses')
    content = ('\n'.join(row.canonical for row in keep) + '\n').encode()
    if len(content) > importer.MAX_IMPORT_BYTES:
        raise apiv1.field_error('content', 'split the list into smaller chunks')
    metadata = dict(input_owner=owner(call), input_sha256=hashlib.sha256(content).hexdigest(),
                    input_size=len(content), allow_private_endpoints=not plan.policy.public_only,
                    source_digest=plan.source_digest)
    proof = json.dumps([plan.collection_id, plan.collection_revision, metadata], sort_keys=True).encode()
    digest = hmac.new(service._input_review_key, proof, hashlib.sha256).hexdigest()
    result = dict(collection_id=plan.collection_id, stage_for_run=True,
                  allow_private_endpoints=not plan.policy.public_only, counts=plan.counts, input_bytes=len(content))
    if not commit:
        return dict(result, state='preview', preview_digest=digest)
    offered = call.body.get('preview_digest', '')
    if not re.fullmatch('[0-9a-f]{64}', offered):
        raise apiv1.ApiError('E_CONFLICT_REVISION', status=409)
    # A committed receipt can be replayed after a service restart. A new
    # write always requires a preview signed by this service instance.
    metadata['input_review'] = hashlib.sha256(offered.encode()).hexdigest()
    scope = jobs.Scope(plan.collection_id, 'unprofiled', 1, filters=metadata)
    identity = json.dumps([call.principal.key_id, plan.collection_id, call.idempotency_key])
    key = 'stage:' + hashlib.sha512(identity.encode()).hexdigest()
    store = workbench.jobs()
    with store._write():
        try:
            job = store.submit('import', scope, idempotency_key=key)
        except jobs.IdempotencyConflict:
            raise apiv1.ApiError('E_CONFLICT_IDEMPOTENCY', status=409) from None
        if job.state == 'queued':
            if (call.expected_revision not in (None, plan.collection_revision)
                    or not hmac.compare_digest(digest, offered)
                    or importer.collection_revision(workbench.conn, plan.collection_id) != plan.collection_revision
                    or not private(workbench.conn, plan.collection_id)):
                raise apiv1.ApiError('E_CONFLICT_REVISION', status=409)
            store.start(job.id)
            _write(workbench.data, job.id, content)
            # Keep the original preview proof and import idempotency digest.
            store.save_checkpoint(job.id, 'staged_counts', dict(candidates=len(keep)), emit=False)
            store.finish(job.id, state='succeeded', reason_code=jobs.CODE_OK)
    return dict(result, state='staged', job_id=job.id, local_input_id=job.id)


def selection(workbench, call, collection):
    """Pin only the metadata of import jobs owned by this key and collection."""
    authorize(call.principal, workbench.clock())
    identifiers = call.body['local_input_ids']
    if (not all(isinstance(value, str) and re.fullmatch('job-[0-9a-f]{16}', value) for value in identifiers)
            or len(set(identifiers)) != len(identifiers)):
        raise apiv1.field_error('local_input_ids', 'expected distinct staged import IDs')
    if not private(workbench.conn, collection):
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
    inputs = []
    counts = []
    store = workbench.jobs()
    for identifier in identifiers:
        try:
            job = store.job(identifier)
        except jobs.JobNotFound:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404) from None
        meta = job.scope.filters
        if (job.kind != 'import' or job.state != 'succeeded' or job.collection_id != collection
                or meta.get('input_owner') != owner(call)):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
        inputs.append((identifier, meta['input_size'], meta['input_sha256'], meta['allow_private_endpoints']))
        saved = (store.checkpoint(identifier, 'staged_counts') or {}).get('state') or {}
        rows = saved.get('candidates')
        counts.append(rows if type(rows) is int and 1 <= rows <= 500_000 else None)
    if len({item[3] for item in inputs}) != 1:
        raise apiv1.field_error('local_input_ids', 'use one endpoint policy for the whole run')
    return inputs, counts


def _read(data, identifier, size, *, consume=None):
    """Read from one private handle. Only a parser needs to retain the snapshot."""
    if os.name == 'nt':
        from proxy_workbench.base.storage import private_windows as private_storage_windows
        try:
            return private_storage_windows.run_input(data, _name(identifier), size, consume=consume)
        except OSError:
            raise jobs.Validation('private input unavailable') from None
    with _directory(data) as folder:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(_name(identifier), flags, dir_fd=folder)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1
                or info.st_mode & 0o377 or info.st_size != size or size > importer.MAX_IMPORT_BYTES):
            raise jobs.Validation('private input unavailable')
        if consume is None:
            return stream.read(size + 1)
        remaining = size
        while remaining:
            block = stream.read(min(remaining, VERIFY_BLOCK_BYTES))
            if not block:
                raise jobs.Validation('private input changed')
            consume(block)
            remaining -= len(block)
            del block
        if stream.read(1):
            raise jobs.Validation('private input changed')


def _verified_bytes(data, item):
    identifier, size, expected, _ = item
    # Parse only the exact bytes verified here. Even a concurrent
    # in-place edit after this point cannot change the approved input.
    content = _read(data, identifier, size)
    if len(content) != size or hashlib.sha256(content).hexdigest() != expected:
        raise jobs.Validation('private input changed')
    return content


@contextmanager
def open_input(data, item):
    with io.TextIOWrapper(io.BytesIO(_verified_bytes(data, item)), encoding='utf-8', newline='') as handle:
        yield handle


def saved_prefix(saved, input_count, *, staged=False):
    """Keep only a cursor consistent with the committed collection counters."""
    cursor = saved.get('input_prefix')
    if not isinstance(cursor, dict):
        return {}
    index, offset, digest = (cursor.get(k) for k in ('index', 'offset', 'digest'))
    charged, total = saved.get('bytes', 0), saved.get('raw_rows', 0)
    if (type(index) is not int or not 1 <= index <= input_count
            or type(charged) is not int or type(offset) is not int or not 0 < offset <= charged
            or not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest)):
        return {}
    # Older staged TXT checkpoints have no per-file row count. The import
    # itself already bounded these canonical files to 500,000 candidates.
    result = dict(index=index, offset=offset, digest=digest)
    if staged and 'rows' not in cursor:
        return result
    rows = cursor.get('rows')
    if type(total) is not int or type(rows) is not int or not 0 <= rows <= min(total, offset):
        return {}
    return dict(result, rows=rows)


def progress(inputs, counts, saved):
    """Count complete files and the saved line boundary, never the cost of a second pass."""
    if not isinstance(inputs, (list, tuple)) or not 1 <= len(inputs) <= 128 or not isinstance(saved, dict):
        return None
    sizes = [item[1] for item in inputs if isinstance(item, (list, tuple)) and len(item) == 4]
    if len(sizes) != len(inputs) or not all(type(n) is int and 0 < n <= importer.MAX_IMPORT_BYTES for n in sizes):
        return None
    if counts is None:
        counts = [None] * len(inputs)
    if (not isinstance(counts, (list, tuple)) or len(counts) != len(inputs)
            or any(n is not None and (type(n) is not int or not 1 <= n <= min(size, 500_000))
                   for n, size in zip(counts, sizes))):
        return None

    completed = saved.get('completed_inputs', {})
    if (not isinstance(completed, dict) or type(saved.get('inputs_total', len(inputs))) is not int
            or saved.get('inputs_total', len(inputs)) != len(inputs)
            or type(saved.get('inputs_done', 0)) is not int or saved.get('inputs_done', 0) != len(completed)):
        return None
    done = [i for i in range(len(inputs)) if str(i + 1) in completed]
    if len(done) != len(completed):
        return None
    for i in done:
        proof = completed[str(i + 1)]
        if (not isinstance(proof, list) or len(proof) != 2 or type(proof[0]) is not int or proof[0] != sizes[i]
                or not isinstance(proof[1], str) or not re.fullmatch('[a-f0-9]{64}', proof[1])):
            return None

    def counters(size, offset, total, rows):
        data = dict(bytes_saved=offset, bytes_total=size, bytes_remaining=size - offset)
        if rows is not None:
            data['candidates_saved'] = rows
        if total is not None:
            data['candidates_total'] = total
            if rows is not None:
                data['candidates_remaining'] = total - rows
        return data

    current = None
    offset = rows = 0
    if 'input_prefix' in saved:
        prefix = saved_prefix(saved, len(inputs), staged=True)
        if not prefix:
            return None
        i = prefix['index'] - 1
        offset, rows = prefix['offset'], prefix.get('rows')
        if (i in done or offset >= sizes[i]
                or rows is not None and counts[i] is not None and rows >= counts[i]):
            return None
        current = dict(index=i + 1, **counters(sizes[i], offset, counts[i], rows))

    offset += sum(sizes[i] for i in done)
    if rows is not None and all(counts[i] is not None for i in done):
        rows += sum(counts[i] for i in done)
    else:
        rows = None
    charged, raw = saved.get('bytes', 0), saved.get('raw_rows', 0)
    if (type(charged) is not int or charged < offset
            or rows is not None and (type(raw) is not int or raw < rows)):
        return None
    result = counters(sum(sizes), offset, sum(counts) if None not in counts else None, rows)
    result.update(inputs_done=len(done), inputs_total=len(inputs))
    if current:
        result['current'] = current
    return result


def resume_prefix(handle, fingerprint, cursor, index):
    """Seek only within the reviewed snapshot, after checking the rules and line boundary."""
    offset = cursor.get('offset')
    if cursor.get('index') != index or type(offset) is not int or offset <= 0:
        return 0, fingerprint
    with handle.buffer.getbuffer() as content:
        if offset >= len(content) or content[offset - 1] != ord('\n'):
            return 0, fingerprint
        prefix = fingerprint.copy()
        prefix.update(content[:offset])
        if prefix.hexdigest() != cursor.get('digest'):
            return 0, fingerprint
    handle.seek(offset)
    return offset, prefix


def completed_digest(fingerprint, item):
    """Bind the parser rules and position to the reviewed ID, size, SHA-256 and policy.

    Only for fully consumed staged inputs. The opener checks the entire
    file against this SHA-256 on every resume, including spent budgets.
    """
    proof = fingerprint.copy()
    proof.update(b'\0staged-v1\0' + json.dumps(item, separators=(',', ':')).encode())
    return proof.hexdigest()


def matches_completed(data, item, fingerprint, saved):
    """Check the reviewed bytes and, for old checkpoints, rules + bytes in one pass."""
    identifier, size, expected, _ = item
    digest = hashlib.sha256()
    current = saved == [size, completed_digest(fingerprint, item)]
    legacy = None if current else fingerprint.copy()

    def consume(block):
        digest.update(block)
        if legacy is not None:
            legacy.update(block)

    _read(data, identifier, size, consume=consume)
    if digest.hexdigest() != expected:
        raise jobs.Validation('private input changed')
    return current or saved == [size, legacy.hexdigest()]


def settled(data, job, saved):
    """Even with zero remaining bytes, distinguish EOF from a cancelled prefix."""
    from ..checks import engine
    inputs = job.scope.filters['local_inputs']
    proofs = saved.get('completed_inputs') or {}
    if len(proofs) != len(inputs):
        return False
    denylist = engine.load_local_denylist(data)
    if denylist.error:
        return False
    for index, item in enumerate(inputs, 1):
        digest = engine._input_fingerprint(index, denylist, item[3], False, engine.DEFAULT_SOURCE_MAX_LINE_BYTES,
                                           engine.DEFAULT_SOURCE_MAX_CANDIDATES)
        if not matches_completed(data, item, digest, proofs.get(str(index))):
            return False
    return True
