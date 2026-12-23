"""Private failure episodes through the real loopback server and CLI, with synthetic measurements."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from io import StringIO
import json
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import digest as target_health_digest, private as target_health_private
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.health import test_api_digest170 as api
from tests.proxies.jobs import test_service_history169 as history, test_watch_jobs_digest171 as watch


def _failed(index, service):
    return httpx.ConnectTimeout('PRIVATE') if (index, service) == (3, 2) else 200


_QUERY = '?digest=true&recurrence=true'


class Recurrence(unittest.TestCase):
    setUp = watch.WatchDigest.setUp
    client = watch.WatchDigest.client
    start = watch.WatchDigest.start
    complete = watch.WatchDigest.complete
    segment = watch.WatchDigest.segment
    hide = watch.WatchDigest.hide
    cli = watch.WatchDigest.cli
    get = api.JobDigest.get
    check = history.History.check

    def series(self):
        return self.check(_failed), self.complete(), self.check(_failed, reverse=True)

    def test_scoped_report_and_batch_cli_follow_paths_with_no_default_cost(self):
        first, passed, key = self.series()
        self.calls.clear()
        before = list(self.conn.iterdump())
        with patch.object(target_health_private, '_recurrence', side_effect=AssertionError):
            plain = self.get(key + '?digest=true')
            self.get(key + '?digest=true&recurrence=false', 304, plain.headers['etag'])
            ordinary = self.cli([key], '--snapshot-digest')
            self.assertNotIn('recurrence', ordinary['jobs'][0]['digest']['services'][1]['history'])
        reply = self.get(key + _QUERY, tag=plain.headers['etag'])
        self.get(key + _QUERY, 304, reply.headers['etag'])
        self.assertIn('no-store', reply.headers['cache-control'])
        for marker in (first, passed, 'PRIVATE', 'TCP_TIMEOUT', 'ConnectTimeout', 'private_comparison',
                       'fresh_ms', 'access_id', 'network_id', *self.keys):
            self.assertNotIn(marker, reply.text)
        result = reply.json()['digest']
        status = dict(scope='path', stage='connection', failed_paths=1, failed_item=3)
        expected = dict(finding='recurrence', evidence='proxy_paths', recoveries=1, recurrences=1,
                        episodes=[dict(status, first_job=1, last_job=1, recovered_job=2),
                                  dict(status, first_job=3, last_job=3, returned_from=1)])
        self.assertEqual(result['services'][1]['history']['recurrence'], expected)
        self.assertEqual(result['services'][0]['history']['recurrence']['episodes'], [])
        for service in result['services']:
            del service['history']['recurrence']
        self.assertEqual(result, plain.json()['digest'])
        ids = [key, 'missing', passed, first, *(f'unavailable-{i}' for i in range(16))]
        with patch.object(target_health_digest, 'measure', wraps=target_health_digest.measure) as measure:
            page = self.cli(ids, '--snapshot-digest', '--recurrence', '--max-requests', '1')
            self.assertEqual(measure.call_count, 3)
        self.assertEqual((page['requested'], page['visible']), (20, 3))
        self.assertEqual(page['jobs'][1], dict(job_id='missing', status=404, code='E_STATE_NOT_FOUND'))
        current, previous, single = [item['digest']['services'][1]['history']['recurrence']
                                     for item in page['jobs'] if item['status'] == 200]
        self.assertEqual(current, expected)
        self.assertEqual(previous['finding'], 'recovered')
        self.assertEqual(single, dict(finding='unknown', evidence='insufficient_jobs'))
        self.assertEqual(self.calls, [])
        self.assertEqual(list(self.conn.iterdump()), before)

    def test_earliest_expiry_without_progress_change_and_visibility_during_watch(self):
        first, passed, key = self.series()
        first_at, = self.conn.execute('SELECT min(started_at) FROM observations WHERE job_id=?', (first,)).fetchone()
        sent, out = [], StringIO()
        send = httpx.AsyncClient.send

        async def watch_request(client, request, **kwargs):
            self.assertEqual(request.url.path, '/v1/jobs/progress')
            self.assertEqual(dict(request.url.params), dict(ids=key, digest='true', recurrence='true'))
            self.assertEqual(request.headers.get('if-none-match'), sent[-1].headers['etag'] if sent else None)
            reply = await send(client, request, **kwargs)
            sent.append(reply)
            if len(sent) == 2:
                self.service.clock = lambda: first_at + proxytool.TARGET_OUTAGE_WINDOW_S + .001
            if len(sent) == 3:
                self.hide(passed)
            return reply

        with (patch.object(httpx.AsyncClient, 'send', watch_request),
              self.assertRaisesRegex(watch_jobs.WatchError, '^request_limit$')):
            asyncio.run(watch_jobs.watch_jobs([key], api_port=self.port, digest=True, recurrence=True,
                                              wait_s=1, max_requests=4, output=out))
        self.assertEqual([reply.status_code for reply in sent], [200, 304, 200, 200])
        rows = [json.loads(line)['jobs'][0] for line in out.getvalue().splitlines()]
        self.assertEqual(len({row['last_seq'] for row in rows}), 1)
        self.assertTrue(all(row['digest']['fresh'] for row in rows))
        initial, stale, hidden = [row['digest']['services'][1]['history']['recurrence'] for row in rows]
        self.assertEqual([initial['evidence'], stale['evidence']], ['proxy_paths', 'historical'])
        self.assertEqual(hidden['episodes'][0]['last_job'], 2)
        self.assertEqual(hidden['recurrences'], 0)
        self.assertNotIn(passed, out.getvalue())

    def test_cached_batch_never_bridges_an_invalid_observation_or_access_change(self):
        _, passed, key = self.series()
        path = 'progress' + _QUERY + '&ids=' + key + ',missing'
        valid = self.get(path)
        tag = valid.headers['etag']
        for field in ('network_id', 'job_id', 'collection_id', 'access_id', 'endpoint_id', 'valid_until'):
            with self.subTest(field=field):
                obs, saved = self.conn.execute('SELECT id,verdict FROM observations WHERE job_id=? LIMIT 1',
                                               (passed,)).fetchone()
                with self.conn:
                    self.conn.execute("UPDATE observations SET verdict=json_set(verdict,?,?) WHERE id=?",
                                      ('$.' + field, 1 if field == 'valid_until' else 'changed', obs))
                changed = self.get(path, tag=tag).json()['items'][0]['digest']
                self.assertEqual(changed['history']['jobs'], 1)
                self.assertEqual(changed['services'][1]['history']['recurrence']['evidence'], 'insufficient_jobs')
                with self.conn:
                    self.conn.execute('UPDATE observations SET verdict=? WHERE id=?', (saved, obs))
                self.get(path, 304, tag)
        with self.conn:
            self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('other',?,'none',2)",
                              (self.keys[0],))
        self.get(key + _QUERY, 404)
        self.assertEqual(self.get(path, tag=tag).json()['visible'], 0)

    def test_other_collections_and_hidden_jobs_never_supply_passes(self):
        self.check(_failed)
        original = self.group
        self.group = db.create_collection(self.conn, 'Other')
        for endpoint in self.keys:
            db.add_member(self.conn, self.group, endpoint, origin='manual')
        self.conn.commit()
        other = self.complete()
        self.grants['reader'] = replace(self.reader, collections=(original, self.group))
        self.group = original
        hidden = self.complete()
        self.hide(hidden)
        current = self.check(_failed)
        with patch.object(target_health_digest, '_private', wraps=target_health_digest._private) as read:
            reply = self.get(current + _QUERY)
            self.assertNotIn(other, reply.text)
            self.assertNotIn(hidden, reply.text)
            self.assertEqual(len(read.call_args_list), 2)
        history = reply.json()['digest']['services'][1]['history']
        self.assertEqual(history['failed_paths'], [1, 1])
        self.assertEqual(history['recurrence']['recurrences'], 0)

    def test_change_and_mixed_interval_break_links(self):
        self.check(_failed)
        self.complete()
        different = self.check(lambda i, s: 500 if (i, s) == (3, 2) else 200)
        self.check(_failed)
        mixed = self.complete()
        latest = self.check(_failed)
        page = self.cli([different, mixed, latest], '--snapshot-digest', '--recurrence')
        changed, gap, current = [row['digest']['services'][1]['history']['recurrence'] for row in page['jobs']]
        self.assertEqual((changed['finding'], changed['episodes'][1]['changes']), ('different_failure', ['result']))
        self.assertEqual(gap['episodes'][1], dict(first_job=3, last_job=4, scope='mixed'))
        self.assertEqual((current['finding'], current['recurrences']), ('first_failure', 0))

    def test_conditional_get_tracks_the_earlier_path_even_with_unchanged_counts(self):
        first, _, key = self.series()
        path = key + _QUERY
        reply = self.get(path)
        with self.conn:
            data = self.conn.execute('SELECT id,verdict FROM observations WHERE job_id=? ORDER BY rowid',
                                     (first,)).fetchall()
            # Move only the first job’s refusal to another path. Preserve the verdict identity and all times.
            rows = [json.loads(data[index][1]) for index in (2, 3)]
            for index in (0, 1):
                row = dict(rows[1 - index])
                for field in ('proxy', 'endpoint_id', 'checked_at', 'valid_until'):
                    row[field] = rows[index][field]
                self.conn.execute('UPDATE observations SET verdict=? WHERE id=?',
                                  (json.dumps(row), data[index + 2][0]))
        changed = self.get(path, tag=reply.headers['etag'])
        old, new = [r.json()['digest']['services'][1]['history'] for r in (reply, changed)]
        self.assertEqual(old['failed_paths'], new['failed_paths'])
        self.assertEqual(new['recurrence']['episodes'][-1]['changes'], ['paths'])

    def test_no_inflight_sharing_with_an_ordinary_digest(self):
        key = self.complete()
        started, release = threading.Event(), threading.Event()
        recurrence = target_health_private._recurrence

        def delayed(*args, **kwargs):
            started.set()
            self.assertTrue(release.wait(5))
            return recurrence(*args, **kwargs)

        with (patch.object(target_health_private, '_recurrence', delayed), ThreadPoolExecutor(1) as pool):
            try:
                first = pool.submit(self.get, key + _QUERY, 403)
                self.assertTrue(started.wait(5))
                ordinary = self.get(key + '?digest=true')
                self.assertNotIn('recurrence', ordinary.json()['digest']['services'][0]['history'])
                self.grants['reader'] = replace(self.reader, permissions=frozenset({'jobs.read'}))
            finally:
                release.set()
            first.result(5)

    def test_writer_hiding_history_when_database_version_is_unavailable(self):
        _, passed, key = self.series()
        path = key + _QUERY
        tag = self.get(path).headers['etag']
        started, release = threading.Event(), threading.Event()
        measure = target_health_digest.measure

        def delayed(*args):
            if args[1]['job_id'] == passed:
                started.set()
                self.assertTrue(release.wait(5))
            return measure(*args)

        with (patch.object(self.service._progress_version, 'sample', return_value=None),
              patch.object(target_health_digest, 'measure', delayed), ThreadPoolExecutor(1) as pool):
            try:
                reading = pool.submit(self.get, path, tag=tag)
                self.assertTrue(started.wait(5))
                self.hide(passed)
            finally:
                release.set()
            trend = reading.result(5).json()['digest']['services'][1]['history']
        self.assertEqual(trend['failed_paths'], [1, 1])
        self.assertEqual(trend['recurrence']['recurrences'], 0)

    def test_permissions_selection_and_local_limits(self):
        key = self.complete()
        tag = self.get(key + _QUERY).headers['etag']
        with patch.object(target_health_digest, '_private', side_effect=AssertionError):
            for permission in self.reader.permissions:
                self.grants['reader'] = replace(self.reader, permissions=self.reader.permissions - {permission})
                self.get(key + _QUERY, 403, tag)
                self.assertEqual(self.cli([key], '--snapshot-digest', '--recurrence', status=2), 'access_denied')
            self.grants['reader'] = replace(self.reader, kind='subscription')
            self.get(key + _QUERY, 403, tag)
            self.grants['reader'] = self.reader
            for query in ('?recurrence=true', '?recurrence=true&digest=false', _QUERY + '&path_service=1',
                          _QUERY + '&recurrence=true', _QUERY + '&wait_s=1', _QUERY + '&progress=true'):
                self.get(key + query, 400)
            self.get('progress' + _QUERY + '&ids=' + ','.join(map(str, range(21))), 400)
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            for option in ([], ['--eta'], ['--snapshot-recovery'], ['--paths', '1']):
                self.assertEqual(self.cli([key], '--recurrence', *option, status=2), 'invalid_arguments')

    def test_inconsistent_or_untrusted_group_is_never_printed(self):
        def refusal(index, service):
            return 500 if index < 3 and service == 2 else 200

        self.check(refusal)
        self.complete()
        key = self.check(refusal)
        ids = ['missing', key]
        data = self.get('progress' + _QUERY + '&ids=' + ','.join(ids)).json()
        result = self.cli(ids, '--snapshot-digest', '--recurrence')
        episode = result['jobs'][1]['digest']['services'][1]['history']['recurrence']['episodes'][1]
        self.assertEqual((episode['scope'], episode['http_status'], episode['returned_from']), ('service', 500, 1))
        for field, value in (('stage', 'PRIVATE'), ('returned_from', 2), ('first_job', True),
                             ('http_status', 400), ('failed_paths', 1), ('changes', ['PRIVATE']), ('url', 'PRIVATE')):
            changed = deepcopy(data)
            changed['items'][1]['digest']['services'][1]['history']['recurrence']['episodes'][1][field] = value
            with self.subTest(field=field), patch.object(watch_jobs._Reader, 'get',
                                                        return_value=(json.dumps(changed).encode(), 'tag')):
                self.assertEqual(self.cli(ids, '--snapshot-digest', '--recurrence', status=2), 'invalid_response')
