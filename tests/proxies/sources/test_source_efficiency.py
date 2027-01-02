"""Source priority and timed follow-ups use only local, scoped evidence."""
from contextlib import asynccontextmanager, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base import i18n
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from proxy_workbench.proxies.sources import desk as sd
from tests.support.workbench_support import add_candidate, store_profile, store_result


NOW = 1_800_000_000
A, B, C, D, E, F = [f'http://192.0.2.{i}:8080' for i in range(1, 7)]


class SourceEfficiency(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(p.Workbench(self.home)).conn
        self.group = db.create_collection(self.conn, 'Selected', collection_id='selected')
        store_profile(self.conn, 'fixture', {})
        self.scope = dict(collection_id=self.group, profile_id='fixture', now=NOW)
        self.number = 0

    def feed(self, name, members, seconds, age=120):
        plan = p.SourcePlan(name, f'https://{name}.invalid/private-list')
        end = NOW - age
        for proxy in set(members):
            if not self.conn.execute('SELECT 1 FROM candidates WHERE proxy=?', (proxy,)).fetchone():
                add_candidate(self.conn, proxy, collection_id=self.group)
            endpoint = db.endpoint_id(proxy)
            self.conn.execute('INSERT OR IGNORE INTO candidate_seen(proxy,source,endpoint_id) VALUES(?,?,?)',
                              (proxy, name, endpoint))
            self.conn.execute('INSERT OR IGNORE INTO membership_source VALUES(?,?,?,?,?,?)',
                              (self.group, endpoint, name, 'public', end, end))
        p.record_source_observation(self.conn, str(end), plan, plan.url, started_at=end-seconds, ended_at=end,
                                    http_state='http_2xx_nonempty', parse_state='complete',
                                    cache_state='last_good', outcome='delivered', status=200, attempts=1)
        observation = self.conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        p.record_source_generation(self.conn, plan, observation, members, state='delivered', now=end)
        return plan

    def latest(self, proxy, score=1, **options):
        options.setdefault('collection_id', self.group)
        options.setdefault('checked_at', NOW - 60)
        store_result(self.conn, ('fixture', proxy, dict(min_target_reliability=score)), **options)

    def test_only_current_exclusive_admissions_per_download_second_change_order(self):
        slow = self.feed('slow', [A, B, C, C], 4)
        shared = self.feed('mirror', [C], .01)
        fast = self.feed('fast', [D], 1)
        tie = self.feed('tie', [E], 1)
        self.feed('disabled', [D], .01)
        for proxy in (A, B, C, D, E):
            self.latest(proxy)
        plans = [slow, shared, tie, fast]
        stats = sd.source_efficiency(self.conn, [p.source_id for p in plans], sample_floor=1, **self.scope)
        self.assertEqual([(r['measured'], r['unique_admitted'], r['per_second']) for r in stats],
                         [(3, 2, .5), (1, 0, 0), (1, 1, 1), (1, 1, 1)])
        with patch.object(sd, '_SQL_BATCH', 2):
            self.assertEqual(sd.prioritize_sources(self.conn, plans, sample_floor=1, **self.scope),
                             [tie, fast, slow, shared])
        self.assertEqual(sd.prioritize_sources(self.conn, plans, **self.scope), plans)
        self.assertEqual(plans, [slow, shared, tie, fast])

    def test_default_threshold_and_original_catalog_records_survive_sorting(self):
        addresses = [f'http://198.51.100.{i}:8080' for i in range(1, sd.SAMPLE_FLOOR + 1)]
        measured = self.feed('measured', addresses, 1)
        record = dict(id=measured.source_id, endpoints=[dict(url=measured.url)], adapter=dict(kind='http'))
        plans = ['https://unmeasured.invalid/list', record]
        for proxy in addresses[:-1]:
            self.latest(proxy)
        self.assertEqual(sd.prioritize_sources(self.conn, plans, **self.scope), plans)
        self.latest(addresses[-1])
        ranked = sd.prioritize_sources(self.conn, plans, **self.scope)
        self.assertIs(ranked[0], record)
        self.assertEqual(ranked[1], plans[0])

    def test_run_spends_one_list_request_on_the_proven_source_only_when_opted_in(self):
        members = [f'http://198.51.100.{i}:8080' for i in range(1, sd.SAMPLE_FLOOR + 1)]
        measured = self.feed('measured', members, 2)
        other = p.SourcePlan('unknown', 'https://other.invalid/list')
        self.conn.commit()
        calls = []

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            calls.append(url)
            body = ('\n'.join(members) + '\n').encode()
            yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

        def client(proxy, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b'ok')),
                                     trust_env=False)

        def cli(command, *args):
            log = io.StringIO()
            with redirect_stdout(log), redirect_stderr(log):
                result = __main__.main([command, '--data', str(self.home), '--collection', self.group,
                                        '--url', 'https://service.invalid/', '--attempts', '1',
                                        '--rate', '0', '--prefilter', '0', '--workers', '1', *args])
            self.assertEqual(result, 0, log.getvalue())

        with patch.object(sd.time, 'time', return_value=NOW) as clock, patch.object(p, 'proxy_client', client), \
                patch.object(p, '_source_stream', feed), patch.object(p, 'normalize', p.normalize_custom), \
                patch.object(p, 'resolve_collect_sources', return_value=[other, measured]):
            cli('scan')
            cli('run', '--collect-max-requests', '1', '--prioritize-sources')
            self.assertEqual(calls, [measured.url])
            clock.return_value += 1  # Collection run IDs include the millisecond.
            cli('run', '--collect-max-requests', '1')
            self.assertEqual(calls, [measured.url, other.url])

    def test_retired_generations_expired_checks_and_foreign_scopes_cannot_earn_credit(self):
        self.feed('current', [A, B], 1, age=300)
        self.feed('current', [B, C, D, E], 2)
        self.feed('stale', [F], 1, age=86400)
        self.latest(A)
        self.latest(B, score=.5)
        self.latest(C, valid_until=NOW)
        self.latest(D, collection_id=db.PUBLIC_COLLECTION_ID)
        self.latest(E, profile_revision=2)
        self.latest(F)
        current, stale = sd.source_efficiency(self.conn, ['current', 'stale'], sample_floor=1, **self.scope)
        self.assertEqual((current['measured'], current['unique_admitted'], current['per_second']), (1, 0, 0))
        self.assertEqual((stale['reason'], stale['per_second']), ('stale_download', None))
        current, = sd.source_efficiency(self.conn, ['current'], min_success=.5, sample_floor=1, **self.scope)
        self.assertEqual(current['per_second'], .5)

    def observation(self, proxy, elapsed, score=1, *, code=None, group=None, profile='fixture'):
        self.number += 1
        at = NOW - 4000 + elapsed
        endpoint = db.endpoint_id(proxy)
        self.conn.execute('INSERT OR IGNORE INTO accesses(id,endpoint_id,mode,access_revision,created_at) '
                          "VALUES(?,?,'none',1,?)", (endpoint, endpoint, at))
        verdict = json.dumps(dict(collection_id=group or self.group, min_target_reliability=score))
        self.conn.execute('INSERT INTO observations(id,endpoint_id,access_id,access_revision,profile_id,'
                          'profile_revision,started_at,finished_at,verdict,error_code) VALUES(?,?,?,1,?,1,?,?,?,?)',
                          (str(self.number), endpoint, endpoint, profile, at, at+1, verdict, code))

    def test_followups_are_per_endpoint_and_sparse_or_unrelated_rows_do_not_count(self):
        self.feed('one', [A, B, C], 1)
        self.feed('two', [A, B], 1)
        for proxy in (A, B, C):
            self.observation(proxy, 0)
        self.observation(A, 299)
        self.observation(A, 300)
        self.observation(A, 326)
        self.observation(B, 330, score=.5)
        self.observation(C, 301, code='TARGET_UNAVAILABLE')
        self.observation(C, 302, group=db.PUBLIC_COLLECTION_ID)
        self.observation(C, 303, profile='other')
        self.observation(A, 900)
        self.observation(B, 960)  # Outside the one-minute follow-up interval.
        self.observation(B, 3600)  # Came back after failing at five minutes.
        self.observation(C, 3610)
        cohort = sd.Cohort(NOW-5000, NOW, collection_id=self.group, profile_id='fixture')
        steps = sd.survival_at_minutes(self.conn, sources=['one', 'two'], cohort=cohort, sample_floor=2)
        self.assertEqual([(s['minutes'], s['sample_size'], s['alive'], s['censored'], s['rate']) for s in steps],
                         [(5, 2, 1, 1, .5), (15, 1, 1, 2, None), (60, 2, 1, 1, .5)])

    def test_cli_reports_download_time_separately_and_no_rate_for_missing_followups(self):
        self.feed('fixture-list', [A], 2)
        self.latest(A)
        self.observation(A, 0)
        self.observation(A, 300)
        self.conn.commit()
        args = ['source', 'compare', 'fixture-list', '--profile-id', 'fixture', '--collection', 'Selected',
                '--sample-floor', '1', '--survival', '--data', str(self.home),
                '--since', str(NOW-5000), '--until', str(NOW)]
        for extra, lang in ((['--json'], 'en'), ([], 'en'), ([], 'ru')):
            output = io.StringIO()
            with patch.object(sd.time, 'time', return_value=NOW), patch.object(i18n, 'LANG', lang), \
                    redirect_stdout(output), redirect_stderr(output):
                code = __main__.main(args + extra)
            text = output.getvalue()
            self.assertEqual(code, 0, text)
            self.assertNotIn('private-list', text)
            if extra:
                result = json.loads(text)
                self.assertEqual(result['efficiency'][0]['per_second'], .5)
                self.assertEqual([s['rate'] for s in result['survival_minutes']], [1, None, None])
            else:
                for words in {'en': ('0.5/s', 'no estimate'), 'ru': ('0.5/с', 'нет оценки')}[lang]:
                    self.assertIn(words, text)
