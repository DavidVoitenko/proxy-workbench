"""Private-list sampling and the ordinary job worker, with only synthetic HTTP."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import sample as source_sample
from tests.proxies.sources import test_source_assessment as fixture
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile


class Command(unittest.TestCase):
    def invoke(self, *args, failed=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = source_sample.main(['--data', str(self.data), '--input', str(self.source),
                                       '--profile', 'fixture', '--collection', 'selected', *args])
        self.assertEqual(code, 2 if failed else 0, (out.getvalue(), err.getvalue()))
        for hidden in (fixture.HOST, '://', 'private-list', 'selected', 'fixture', 'secret', str(self.data)):
            self.assertNotIn(hidden, out.getvalue() + err.getvalue())
        if failed:
            self.assertEqual(out.getvalue(), '')
            return json.loads(err.getvalue())['error']
        self.assertEqual(err.getvalue(), '')
        return out.getvalue()


class Sample(Command):
    setUp = fixture.Assessment.setUp
    save = staticmethod(fixture.Assessment.save)
    snapshot = fixture.Assessment.snapshot

    def test_scoped_counts_and_local_report(self):
        before = self.snapshot()
        with patch.object(source_sample.time, 'time', return_value=fixture.NOW):
            text = self.invoke('--output', str(self.output))
            result = json.loads(self.invoke('--json'))
        self.assertEqual(result, json.loads(self.output.read_text()))
        self.assertIn('7', text)
        self.assertEqual([result[k] for k in ('unique', 'sampled', 'known', 'new')], [7, 7, 6, 1])
        self.assertEqual([result[k] for k in ('passed', 'failed', 'expired', 'unchecked')], [1, 2, 1, 3])
        self.assertEqual([result[k] for k in ('no_result', 'inconclusive', 'pass_rate')], [2, 1, .3333])
        self.assertEqual(self.invoke('--output', str(self.output), failed=True), 'output_exists')
        self.assertEqual(before, self.snapshot())

    def test_order_and_duplicates_cannot_bias_selection_or_expand_the_lookup(self):
        values = [f'http://{fixture.HOST}:{50000+i}' for i in range(120)]
        observed = []
        lookup = source_sample.assessment._lookup

        def watch(conn, addresses, *args):
            observed.append(addresses)
            return lookup(conn, addresses, *args)

        with patch.object(source_sample.assessment, '_lookup', watch):
            for rows, seed in ((values, 7), (list(reversed(values)) + values[:90], 7), (values, 8)):
                self.source.write_text('\n'.join(rows))
                result = json.loads(self.invoke('--seed', str(seed), '--json'))
                self.assertEqual((result['unique'], result['sampled'], result['unchecked']), (120, 50, 50))
                self.assertEqual(len(observed[-1]), 50)
                self.assertIsNone(result['pass_rate'])
        self.assertEqual(observed[0], observed[1])
        self.assertNotEqual(observed[0], observed[2])
        self.assertNotEqual(observed[0], set(values[:50]))

    def test_confirmation_scope_bounds_and_input_safety(self):
        before = self.snapshot()
        for args in (('--size', '51'), ('--size', '0'), ('--seed', '-1'), ('--queue-check',), ('--confirm',),
                     ('--collection', db.PUBLIC_COLLECTION_ID), ('--input', 'https://secret.invalid'),
                     ('--profile-revision', '2'), ('--output', str(self.data / 'out.json'))):
            self.invoke(*args, failed=True)
        self.assertEqual(before, self.snapshot())
        self.source.write_text(json.dumps({'data': [{'proxy': fixture.A}, {'proxy': fixture.B}],
                                            'next': 'https://secret.invalid/'}))
        self.assertEqual(json.loads(self.invoke('--source-format', 'page-json', '--json'))['sampled'], 2)


class SampleWorker(Command):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.data.mkdir()
        self.source = self.home / 'private-list.txt'
        self.source.write_text('\n'.join((fixture.A, fixture.A, fixture.B, fixture.C)))
        db.migrate(self.data)
        config = proxytool.validate_targets([dict(url='https://owner.invalid/health', contains='ok')],
                                           SimpleNamespace(attempts=1, timeout=1, max_bytes=1024))
        with closing(db.connect(self.data)) as conn:
            db.create_collection(conn, 'Private', collection_id='selected')
            store_profile(conn, 'fixture', config)
            for address in (fixture.A, fixture.B, fixture.D):
                add_candidate(conn, address, collection_id='selected')
            add_candidate(conn, fixture.C)
        self.pointer = self.data / 'exports' / 'current.json'
        self.pointer.parent.mkdir()
        self.pointer.write_bytes(b'{"generation":"unchanged"}')
        self.profile = self.data / 'last-profile.txt'
        self.profile.write_bytes(b'unchanged')
        self.calls = []
        self.enterContext(patch.object(proxytool, 'proxy_client', self.client))
        self.collect = self.enterContext(patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError))

    def client(self, address, config):
        async def answer(request):
            self.calls.append(address)
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def test_check_pins_intersection_and_never_switches_publication(self):
        result = json.loads(self.invoke('--queue-check', '--confirm', '--json'))
        self.assertEqual((result['sampled'], result['queued_members']), (3, 2))
        self.assertFalse(self.calls)
        with closing(db.connect(self.data)) as conn:
            store = jobs.JobStore(conn)
            job, = store.jobs()
            self.assertEqual((job.kind, job.state, job.scope.budgets['max_items']), ('check', 'queued', 2))
            self.assertEqual({item.endpoint_id for item in store.items(job.id)},
                             {db.endpoint_id(fixture.A), db.endpoint_id(fixture.B)})
            add_candidate(conn, fixture.C, collection_id='selected')
        with patch.object(proxytool, 'export', wraps=proxytool.export) as export:
            completed, = jobrunner.JobRunner(self.data).run_pending()
            self.assertEqual(completed['state'], 'succeeded', completed)
            export.assert_not_called()
        self.assertCountEqual(self.calls, [fixture.A, fixture.B])
        self.collect.assert_not_called()
        self.assertEqual(self.pointer.read_bytes(), b'{"generation":"unchanged"}')
        self.assertEqual(self.profile.read_bytes(), b'unchanged')
        self.assertEqual(json.loads(self.invoke('--json'))['passed'], 2)

    def test_member_removal_does_not_substitute_another_candidate(self):
        self.invoke('--queue-check', '--confirm')
        with closing(db.connect(self.data)) as conn:
            conn.execute('DELETE FROM membership WHERE collection_id=? AND endpoint_id=?',
                         ('selected', db.endpoint_id(fixture.B)))
        jobrunner.JobRunner(self.data).run_pending()
        self.assertEqual(self.calls, [fixture.A])
        self.assertEqual(self.pointer.read_bytes(), b'{"generation":"unchanged"}')
        self.assertEqual(self.profile.read_bytes(), b'unchanged')

    def test_changed_endpoint_cannot_start(self):
        self.invoke('--queue-check', '--confirm')
        with closing(db.connect(self.data)) as conn:
            conn.execute('UPDATE endpoints SET canonical=? WHERE id=?', (fixture.F, db.endpoint_id(fixture.A)))
        finished, = jobrunner.JobRunner(self.data).run_pending()
        self.assertEqual(finished['state'], 'failed')
        self.assertFalse(self.calls)

    def test_changed_profile_stops_before_transport(self):
        self.invoke('--queue-check', '--confirm')
        with closing(db.connect(self.data)) as conn:
            conn.execute("UPDATE profiles SET config='{}' WHERE id='fixture'")
        finished, = jobrunner.JobRunner(self.data).run_pending()
        self.assertEqual(finished['state'], 'failed')
        self.assertFalse(self.calls)
        self.collect.assert_not_called()
