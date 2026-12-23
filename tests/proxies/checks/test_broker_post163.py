"""One recorded owner POST through the tracked writer and the offline Broker adapter."""
import asyncio
import hashlib
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import probes, engine as proxytool
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.results import quick_find
from tests.integrations.proxybroker import test_broker231 as release, test_broker245 as index
from tests.project import test_brokercli210 as commands
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate


class SavedPost(unittest.TestCase):
    cli = commands.QueuePrefix.cli

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE')))
        wb = self.enterContext(proxytool.Workbench(self.home))
        self.wb = wb
        self.conn = wb.conn
        self.group = db.create_collection(self.conn, 'Local', collection_id='col-owner')
        self.uris = [f'http://192.0.2.{n}:8080' for n in (1, 2, 3)]
        for uri in self.uris:
            add_candidate(self.conn, uri, collection_id=self.group, origin='manual')
        target = dict(url='http://owner.invalid:8081/PRIVATE/control?version=1', method='POST', own=True,
                      scope='trusted', headers={}, statuses=[200], sha256=None, contains=None)
        other = dict(target, method='GET', url='https://owner.invalid/PRIVATE/get')
        config = dict(mode='custom', attempts=1, timeout=8, max_bytes=262144, targets=[target, other])
        probes.build_plan(dict(mode='custom', options=dict(attempts=1), targets=config['targets']))
        self.config = config
        profile = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:20]
        self.opts = dict(source=proxybroker.PrivateCollection(self.home, self.group, 1, profile, 1), confirm_owner=True)
        self.args = ['--data', str(self.home), '--collection', self.group, '--collection-revision', '1',
                     '--profile', profile, '--profile-revision', '1', '--confirm-owner']
        job = proxytool.submit_scan_job(wb, self.conn, 'check', profile=profile, profile_revision=1,
                                        collection_id=self.group, candidates=self.uris)
        calls = []

        def synthetic(proxy, config):
            # Drive the scanner's own header observer in memory. The third
            # transport supplies no POST trace despite a successful response.
            async def answer(request):
                method = request.method
                calls.append((proxy, method))
                trace = request.extensions['trace']

                async def sent(verb):
                    await trace('http11.send_request_headers.started', {'request': SimpleNamespace(method=verb)})
                    await trace('http11.send_request_headers.complete', {})

                if method == 'GET':
                    await sent(b'CONNECT')
                    await trace('http11.receive_response_headers.complete', {'return_value': (b'HTTP/1.1', 200)})
                if method != 'POST' or proxy != self.uris[-1]:
                    await sent(method.encode())
                return httpx.Response(200, content=b'OK')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(proxytool, 'proxy_client', synthetic):
            asyncio.run(proxytool.scan(self.conn, config, workers=1, rate=0, progress=False, collection_id=self.group,
                                       job_id=job, job_store=wb.jobs()))
        self.assertEqual(wb.jobs().finish(job).state, 'succeeded')
        self.assertCountEqual(calls, [(uri, method) for uri in self.uris for method in ('GET', 'POST')])
        self.enterContext(patch.object(proxytool, 'proxy_client', side_effect=AssertionError('unexpected client')))
        self.enterContext(patch.object(quick_find, '_queue', side_effect=AssertionError('unexpected job')))
        raw, self.obs = self.conn.execute('SELECT payload,observation_id FROM results WHERE proxy=?',
                                          (self.uris[0],)).fetchone()
        self.row = json.loads(raw)

    def update(self, row, mirror=True):
        raw = json.dumps(row) if type(row) is dict else row
        self.conn.execute('UPDATE results SET payload=? WHERE observation_id=?', (raw, self.obs))
        if mirror:
            self.conn.execute('UPDATE observations SET verdict=? WHERE id=?', (raw, self.obs))
        self.conn.commit()

    def test_find_cli_and_run_only_emit_the_observed_method(self):
        before = list(self.conn.iterdump())
        flags = ['find', '--types', 'HTTP', 'HTTPS', '--post', '-f', 'json']
        out, err = self.cli(*flags, *self.args, '--legacy-output', '--show-stats')
        actual = json.loads(out)
        self.assertEqual(json.loads(err)['selected'], 2)
        self.assertCountEqual([row['host'] for row in actual], ['192.0.2.1', '192.0.2.2'])
        self.assertTrue(all(row['types'] == [dict(type='HTTP', level='')] for row in actual))
        self.assertEqual(self.cli(*flags, *self.args, '--strict'), ('[]\n', ''))
        self.assertEqual(self.cli('find', *self.args, '--post', '--types', 'HTTPS'), ('', ''))
        self.assertEqual(len(json.loads(self.cli('find', *self.args, '-p', 'HTTPS', '-s', '--json')[0])), 3)
        script = self.home / 'wrapper.py'
        script.write_text('from proxybroker.cli import cli\ncli()\n')
        self.assertEqual(json.loads(self.cli('run', *self.args, script, *flags)[0]), actual)
        script.write_text('''import asyncio
from proxybroker import Broker
async def read():
    broker = Broker()
    await broker.find(post=False)
    while (item := await broker.queue.get()) is not None:
        print(item.uri)
asyncio.run(read())
''')
        result = self.cli('run', *self.args, '--post', script)
        self.assertCountEqual(result[0].splitlines(), self.uris[:2])
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_original_parser_and_positional_queue(self):
        parser, _ = release.release_reader()
        flags = ['find', '--types', 'http', '--strict', '--post', '-l', '1']
        original = parser.parse_args(flags)
        with proxybroker.local_proxybroker(**self.opts) as module:
            from proxybroker.cli import create_parser
            parsed = create_parser().parse_args(flags)
            self.assertIs(parsed.post, original.post)
            self.assertTrue(parsed.post)
            broker = module.Broker()
            asyncio.run(broker.find(original.types, original.data, original.countries, original.post, original.strict,
                                    original.dnsbl, original.limit))
            item, = index.drain(broker.queue)
            self.assertIn(item.uri, self.uris[:2])
            self.assertIsNone(item._post_digest)
            self.assertEqual(item.types, {'HTTP': None})

    def test_socks5_requires_a_complete_unauthenticated_exchange(self):
        uri = 'socks5://192.0.2.4:1080'
        add_candidate(self.conn, uri, collection_id=self.group, origin='manual')
        profile = self.opts['source'].profile
        job = proxytool.submit_scan_job(self.wb, self.conn, 'check', profile=profile, profile_revision=1,
                                        collection_id=self.group, candidates=[uri])

        async def measured(proxy, config, limiter):
            wire = dict(hello=[5, 1, 0], selection=[5, 0], command=[5, 1], reply=[5, 0])
            samples = [dict(s, wire=wire) for s in self.row['samples']]
            mode, _ = proxytool.probe_plan(config)
            row = proxytool.summarize(proxy, samples, config)
            return proxytool._stamp_evidence(dict(row, mode=mode.name),
                                             proxytool.plan_outcome_of(proxy, config, mode, samples))

        asyncio.run(proxytool.scan(self.conn, self.config, workers=1, rate=0, progress=False, probe=measured,
                                   collection_id=self.group, job_id=job, job_store=self.wb.jobs()))
        self.assertEqual(self.wb.jobs().finish(job).state, 'succeeded')
        raw, self.obs = self.conn.execute('SELECT payload,observation_id FROM results WHERE proxy=?', (uri,)).fetchone()
        row = json.loads(raw)
        broker = proxybroker.Broker(**self.opts)
        asyncio.run(broker.find(types=['SOCKS5'], post=True, strict=True))
        item, = index.drain(broker.queue)
        self.assertEqual(item.uri, uri)
        self.assertEqual(item.types, {'SOCKS5': None})
        row['samples'][0]['wire']['reply'] = [5, 1]
        self.update(row)
        asyncio.run(broker.find(post=True, data=[uri]))
        self.assertEqual(index.drain(broker.queue), [])

    def test_queue_and_page_recheck_access_expiry_and_history(self):
        async def run():
            direct = proxybroker.Broker(**self.opts)
            with proxybroker.local_proxybroker(**self.opts) as module:
                legacy = module.Broker()
                for broker in (direct, legacy):
                    for invalid in (None, 1, 'true'):
                        with self.assertRaisesRegex(proxybroker.BrokerError, 'unsupported_mode'):
                            await broker.find(post=invalid)
                        self.assertEqual(index.drain(broker.queue), [])
                    await broker.find(types=['HTTP'], post=True, strict=True, data=[self.uris[0]])
                    item, = index.drain(broker.queue)
                    self.assertEqual(item.uri, self.uris[0])
                    self.assertEqual(item.valid_until, item.checked_at + 900)
                    self.assertIsNone(item._post_digest)
                    self.assertNotIn('PRIVATE', str(item.as_json()))
                    await broker.find(post=True, data=[(item.host, item.port, ['HTTPS'])])
                    self.assertEqual(index.drain(broker.queue), [])
                    await broker.find(post=True, data='<Proxy DE 0.01s [HTTP] 192.0.2.3:8080>')
                    self.assertEqual(index.drain(broker.queue), [])
                    await broker.find(post=True, dnsbl=['zone.invalid'])
                    self.assertEqual(index.drain(broker.queue), [])
                    with patch.object(time, 'time', return_value=item.valid_until):
                        await broker.find(post=True, data=[item.uri])
                        self.assertEqual(index.drain(broker.queue), [])
                    with self.assertRaisesRegex(proxybroker.BrokerError, 'unsupported_mode'):
                        await broker.grab(post=True)
                    self.assertEqual(index.drain(broker.queue), [])
                cursor = await direct.find(post=True, page_size=1)
                self.assertIsNotNone(cursor)
                first, = index.drain(direct.queue)
                self.assertIsNone(await direct.find(post=True, page_size=1, cursor=cursor))
                second, = index.drain(direct.queue)
                self.assertNotEqual(first.uri, second.uri)
                with self.assertRaisesRegex(proxybroker.BrokerError, 'invalid_cursor'):
                    await direct.find(page_size=1, cursor=cursor)
                self.assertEqual(index.drain(direct.queue), [])
                # Keep the displayed row identical but replace its history copy.
                self.update(dict(self.row, score=1))
                await legacy.find(post=True, data=[self.uris[0]])
                self.assertEqual(index.drain(legacy.queue), [])
                with self.assertRaisesRegex(proxybroker.BrokerError, 'invalid_cursor'):
                    await direct.find(page_size=1, cursor=cursor, post=True)
                self.assertEqual(index.drain(direct.queue), [])
                self.conn.execute("UPDATE accesses SET access_revision=2 WHERE endpoint_id=?",
                                  (self.row['endpoint_id'],))
                self.conn.commit()
                await direct.find(post=True, data=[self.uris[0]])
                self.assertEqual(index.drain(direct.queue), [])
        asyncio.run(asyncio.wait_for(run(), 10))

    def test_contradictions_in_both_copies_and_in_the_job(self):
        broker = proxybroker.Broker(**self.opts)
        sample, get = self.row['samples']
        outcome, other = self.row['probe_targets']

        async def check():
            await broker.find(post=True, data=[self.uris[0]])
            self.assertEqual(index.drain(broker.queue), [])
            self.assertTrue(broker.queue.empty())

        async def run():
            self.update(dict(self.row, score=1), mirror=False)
            await check()
            self.update(json.dumps(self.row).replace('"method":', '"method":"GET","method":'))
            await check()
            for fields in (dict(method='GET'), dict(headers_sent=1), dict(target=False), dict(target=1),
                           dict(attempt=2), dict(confirmation=True), dict(outcome='verification_required'),
                           dict(status=302), dict(error_code='failed'), dict(tls_verified=True),
                           dict(url='http://elsewhere.invalid/'), dict(auth_configured=True), dict(body='PRIVATE'),
                           dict(wire={'connect': True, 'status': 200}), dict(budget_limited=True)):
                with self.subTest(sample=fields):
                    self.update(dict(self.row, samples=[dict(sample, **fields), get]))
                    await check()
            for fields in (dict(url=outcome['url'] + '0'), dict(method='HEAD'), dict(attempts=True),
                           dict(status=201), dict(http_responses=0), dict(successes=2), dict(skipped=True)):
                with self.subTest(target=fields):
                    self.update(dict(self.row, probe_targets=[dict(outcome, **fields), other]))
                    await check()
            for values in (dict(probe_targets=[other, outcome]), dict(samples=[sample, sample]),
                           dict(requests=True), dict(check_passed=False), dict(evidence='unknown'),
                           dict(is_working=False), dict(aborted=True), dict(network_id='other'),
                           dict(observation_id='other'), dict(method='HEAD')):
                self.update(dict(self.row, **values))
                await check()
            self.update(self.row)
            self.conn.execute("UPDATE job SET scope_json=json_set(scope_json,'$.profile_digest','other')")
            self.conn.commit()
            await check()
            self.conn.execute("UPDATE job SET scope_json=json_set(scope_json,'$.profile_digest',profile_id)")
            self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE observation_id=?', (self.obs,))
            self.conn.commit()
            await check()
        asyncio.run(asyncio.wait_for(run(), 10))

    def test_no_other_sources_tls_or_profile_substitution(self):
        target = self.home / 'PRIVATE.json'
        file = self.home / 'fresh.json'
        file.write_text('[]')
        for flags in (['find', '--file', file, '--post'], ['find', *self.args, '--post', '--verify-ssl'],
                      ['grab', *self.args, '--post']):
            self.cli(*flags, '-o', target, error='invalid_arguments')
        for flags in (['--post'], ['--lvl', 'High'], ['--dnsbl', 'zone.invalid']):
            self.cli('serve', '--data', self.home, '--list-accounts', *flags, error='invalid_arguments')
        self.cli('find', *self.args[:-1], '--post', error='owner_confirmation_required')
        script = self.home / 'never.py'
        script.write_text('raise AssertionError()')
        self.cli('run', '--file', file, '--confirm-owner', '--post', script, error='invalid_arguments')
        for fields in (dict(attempts=2), dict(confirm_passed=True),
                       *(dict(targets=[dict(self.config['targets'][0], **values)]) for values in
                         (dict(own=False), dict(scope='public'), dict(method='GET'), dict(url='https://owner.invalid/'),
                          dict(auth_configured=True), dict(body_bytes=1), dict(headers={'Cookie': 'PRIVATE'})))):
            config = dict(self.config, **fields)
            encoded = json.dumps(config, sort_keys=True)
            profile = hashlib.sha256(encoded.encode()).hexdigest()[:20]
            self.conn.execute('INSERT INTO profiles(id,digest,config,created_at) VALUES (?,?,?,?)',
                              (profile, profile, encoded, time.time()))
            self.conn.commit()
            opts = dict(self.opts, source=proxybroker.PrivateCollection(self.home, self.group, 1, profile, 1))
            with self.assertRaisesRegex(proxybroker.BrokerError, '^unsupported_mode$'):
                with proxybroker.local_proxybroker(**opts, post=True):
                    self.fail('unexpected import')
        self.conn.execute("UPDATE profiles SET digest='other' WHERE id=?", (self.opts['source'].profile,))
        self.conn.commit()
        self.cli('find', *self.args, '--post', '-o', target, error='unsupported_mode')
        self.cli('run', *self.args, '--post', script, error='unsupported_mode')
        self.assertFalse(target.exists())
