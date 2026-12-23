"""Sample a local source against saved evidence in one private collection."""
from __future__ import annotations

import hashlib
import heapq
import json
import sqlite3
import sys
import time
from contextlib import ExitStack, closing

from proxy_workbench.base.storage import db
from ..jobs import runner as jobrunner, store as jobs
from proxy_workbench.base import maintenance
from ..history import orphans
from ..checks import engine as proxytool
from . import catalog as source_catalog
from . import assessment
from proxy_workbench.base.i18n import tr
from proxy_workbench.sites.regions.redirect_compare import write_new_file


MAX_SAMPLE = 50


def _parser():
    parser = assessment._Parser(prog='proxy-workbench source-sample', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, help='closed Workbench data directory')
    parser.add_argument('--input', required=True, help='one local list you are authorized to assess')
    parser.add_argument('--source-format', choices=source_catalog.USER_SOURCE_FORMATS, default='line')
    parser.add_argument('--collection', required=True, help='existing private collection ID')
    parser.add_argument('--profile', required=True, help='existing profile ID without revision suffix')
    parser.add_argument('--profile-revision', type=int, default=1)
    parser.add_argument('--size', type=int, default=MAX_SAMPLE, help='sample size, 1 to 50')
    parser.add_argument('--seed', type=int, default=0, help='public sampling seed, 0 to 4294967295')
    parser.add_argument('--json', action='store_true', help='print aggregate JSON instead of text')
    parser.add_argument('--output', help='create a new aggregate JSON file outside the data directory')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--resume', metavar='JOB', help='continue this paused sample with its remaining limits')
    action.add_argument('--queue-check', action='store_true', help='queue only sampled existing members')
    parser.add_argument('--confirm', action='store_true', help='confirm permission to check these members')
    return parser


def _sample(addresses, size, seed):
    """Bottom-k on distinct canonical entries, independent of input order or evidence."""
    prefix = b'pwb-source-sample-v1\0' + seed.to_bytes(4, 'big')
    return heapq.nsmallest(size, addresses, key=lambda a: (hashlib.sha256(prefix + a.encode()).digest(), a))


def _private_scope(conn, args):
    scope, policy = assessment._scope(conn, args.collection, args.profile, args.profile_revision)
    if not conn.execute("SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                        (args.collection,)).fetchone():
        raise assessment.Refusal('private_collection_required')
    return scope, policy


def _sample_key(kind, addresses, size):
    # Local lookup only. The key covers the entire normalized input, even
    # entries outside the sample. No source path, URL or new address is saved.
    return 'sample1-' + jobs._digest(kind, size, sorted(addresses))[:56]


def _job_scope(collection, profile, revision, digest, members):
    return jobs.Scope(collection, profile, revision, profile_digest=digest,
                      filters=dict(source_sample=True, reuse_fresh=False, max_per_host=1),
                      budgets=dict(max_items=len(members), workers=2, rate=2, max_requests=100,
                                   max_seconds=60, max_bytes=2 * 1024 * 1024))


def _submit(store, key, seed, selection, *, idempotency_key=None):
    members = selection[-1]
    items = [jobs.QueueItem(endpoint, access_id=proxytool.PUBLIC_ACCESS_ID, access_revision=1)
             for endpoint, _ in members]
    job = store.submit('check', _job_scope(*selection), items, idempotency_key=idempotency_key)
    store.save_checkpoint(job.id, key, dict(seed=seed, membership=jobs._digest(members)), emit=False)
    return job


def _matches(store, job, key, seed, selection):
    members = selection[-1]
    saved = store.checkpoint(job.id, key)
    if (not members or not saved or job.kind != 'check'
            or (job.collection_id, job.profile_id, job.profile_revision) != selection[:3]
            or job.scope.canonical() != _job_scope(*selection).canonical()
            or saved['state'] != dict(seed=seed, membership=jobs._digest(members))):
        return False
    # Verify the actual queue, including the public access revision, before
    # handing it back to the worker. Never reconstruct or extend the queue.
    items = store.items(job.id, limit=MAX_SAMPLE + 1)
    return (len(items) == len(members) and jobs._input_digest('check', job.scope, items) == job.input_digest
            and all(item.item_id == item.endpoint_id == endpoint and item.access_id == proxytool.PUBLIC_ACCESS_ID
                    and item.access_revision == 1 for item, (endpoint, _) in zip(items, members)))


def _queue(data, args, selected, known, key):
    """Freeze the existing members in a check job. Never enqueue the whole collection."""
    if not known:
        raise assessment.Refusal('no_sample_members')
    orphans._snapshot(data)
    with ExitStack() as stack:
        for name in orphans.LOCKS:
            path = data / name
            if name == 'workbench.lock' or path.exists():
                stack.enter_context(maintenance.exclusive_lock(path))
        orphans._snapshot(data)
        uri = (data / db.DB_FILENAME).as_uri() + '?mode=rw'
        conn = stack.enter_context(closing(sqlite3.connect(uri, uri=True, timeout=0)))
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN IMMEDIATE')
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            raise assessment.Refusal('unsupported_database')
        scope, _ = _private_scope(conn, args)
        wb = proxytool.Workbench(data, conn=conn)
        profile, revision, config = jobrunner.resolve_profile(wb, scope.profile_id, scope.profile_revision, active=True)
        if profile != args.profile or revision != args.profile_revision or not config.get('targets'):
            raise assessment.Refusal('invalid_profile')
        frozen = []
        for address in selected:
            endpoint = db.endpoint_id(address)
            row = conn.execute('SELECT m.added_at FROM membership m JOIN endpoints e ON e.id=m.endpoint_id '
                               'WHERE m.collection_id=? AND e.id=? AND e.canonical=?',
                               (scope.collection_id, endpoint, address)).fetchone()
            if bool(row) != (address in known):
                raise assessment.Refusal('membership_changed')
            if row:
                frozen.append((endpoint, row[0]))
        selection = (scope.collection_id, profile, revision, jobrunner._sample_profile_digest(config),
                     tuple(sorted(frozen)))
        store = wb.jobs()
        if args.resume is not None:
            job = store.job(args.resume)
            if job.state != 'paused' or not _matches(store, job, key, args.seed, selection):
                raise assessment.Refusal('sample_not_resumable')
            job = store.resume(job.id, scope=job.scope)
        else:
            job = _submit(store, key, args.seed, selection)
        pending = store.unfinished(job.id)
        conn.commit()
        return job.id, pending


def _report(args):
    if (args.queue_check or args.resume is not None) != args.confirm:
        raise assessment.Refusal('confirmation_required')
    if args.confirm and args.output is not None:
        raise assessment.Refusal('separate_queue_and_output')
    if not 1 <= args.size <= MAX_SAMPLE or not 0 <= args.seed < 2**32:
        raise assessment.Refusal('invalid_sample')
    if (not 1 <= args.profile_revision <= 2**31 - 1 or not 0 < len(args.collection) <= 256
            or not 0 < len(args.profile) <= 256 or '@' in args.profile or args.profile == 'unprofiled'):
        raise assessment.Refusal('invalid_scope')
    data = assessment._local(args.data)
    if not data.is_dir():
        raise assessment.Refusal('local_data_required')
    (source, addresses), = assessment._read_inputs([assessment._local(args.input)], args.source_format)
    selected = _sample(addresses, args.size, args.seed)
    with assessment._saved_snapshot(data) as conn:
        scope, policy = _private_scope(conn, args)
        known, verdicts = assessment._lookup(conn, set(selected), scope, policy, time.time())
    counts = assessment._summarize(selected, known, verdicts)
    report = dict(schema_version=1, mode='saved_sample', source_format=args.source_format,
                  profile_revision=args.profile_revision, method='sha256-bottom-k-v1', seed=args.seed,
                  requested=args.size, sampled=len(selected), **source, **counts)
    report['unchecked'] = counts['no_result'] + counts['inconclusive']
    job = None
    if args.confirm:
        key = _sample_key(args.source_format, addresses, args.size)
        job, report['queued_members'] = _queue(data, args, selected, known, key)
    return report, job


def _text(report, job):
    lines = [tr('Выборка {sampled} из {unique} уникальных кандидатов. Зерно {seed}.',
                'Sampled {sampled} of {unique} unique candidates with seed {seed}.').format(**report),
             tr('В коллекции {known}. Новых {new}.', 'Members {known}. New {new}.').format(**report),
             tr('Успешных {passed}, неудачных {failed}, просроченных {expired}.',
                'Passed {passed}, failed {failed}, expired {expired}.').format(**report),
             tr('Без результата {no_result}, недостаточно данных {inconclusive}.',
                'No result {no_result}, inconclusive {inconclusive}.').format(**report)]
    if job:
        lines.append(tr('В очередь добавлено {queued_members}. Задание {job}. Оценка до проверки.',
                        'Queued {queued_members} members in job {job}. Counts precede the check.').format(job=job, **report))
    return '\n'.join(lines) + '\n'


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        report, job = _report(args)
        encoded = json.dumps(report, separators=(',', ':'), sort_keys=True) + '\n'
        if args.output is not None:
            output = assessment._local(args.output)
            if output.resolve().is_relative_to(assessment._local(args.data).resolve()):
                raise assessment.Refusal('output_inside_data')
            write_new_file(output, encoded)
        sys.stdout.write(encoded if args.json else _text(report, job))
        return 0
    except assessment.Refusal as exc:
        code = str(exc)
    except (orphans.ReportError, RuntimeError):
        code = 'closed_database_required'
    except FileExistsError:
        code = 'output_exists'
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, OverflowError, AttributeError, jobs.JobError):
        code = 'cannot_assess'
    print(json.dumps({'error': code}), file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
