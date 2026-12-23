"""Private HTTP levels from synthetic saved echoes. No proxy or judge server."""
import ast
import asyncio
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
import warnings

from proxy_workbench.proxies.checks import anonymity, engine as proxytool, reputation, wire_report
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker_match185 as collection, test_broker231 as pipes
from tests.project import test_brokercli210 as commands
from tests.support.workbench_support import store_profile, store_result


class SavedLevels(unittest.TestCase):
    cli = commands.QueuePrefix.cli
    add = collection.StrictTypes.add
    judge = 'http://echo.invalid/PRIVATE/echo?format=json'

    def setUp(self):
        collection.StrictTypes.setUp(self)
        policy = reputation.make_policy(dict(dnsbl_enabled=True, dnsbl_zones=['zone.invalid']))
        config = dict(self.config, anonymity=dict(judge_url=self.judge), reputation=policy)
        profile = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:20]
        store_profile(self.conn, profile, config, revision=1)
        self.options[-4], self.options[-2] = profile, '1'
        self.source = proxybroker.PrivateCollection(self.home, self.group, 1, profile, 1)
        self.opts = dict(source=self.source, confirm_owner=True, judges=[self.judge])
        self.flags = [*self.options, '--judge', self.judge, '-p', 'HTTP']
        self.rows = {}
        raw = self.conn.execute('SELECT proxy, payload FROM results WHERE profile_revision=2').fetchall()
        for uri, payload in raw:
            n = int(uri.split(':')[1].split('.')[-1])
            body = {2: b'{"origin":"198.51.100.8", "Via":"proxy"}',
                    3: b'{"origin":"198.51.100.7"}'}.get(n, b'{"origin":"198.51.100.8"}')
            baseline = {'198.51.100.7'}
            detail = anonymity.classify_detail(body, baseline)
            echo = anonymity.result(detail['level'], detail['signals'], exit_address=detail['exit_ip'])
            echo['observation'] = wire_report.judge_fields(SimpleNamespace(status_code=200),
                                                          dict(bytes=len(body)), baseline)
            row = dict(json.loads(payload), anonymity=echo, job_id='owned-test')
            row['reputation'] = dict(status='clean', checked_at=row['checked_at'] - 1,
                                     policy_digest=policy['digest'], dnsbl=[dict(zone='zone.invalid', status='clear')])
            row = store_result(self.conn, (profile, uri, row), collection_id=self.group, job_id=row['job_id'])
            obs = proxytool.record_observation(self.conn, row, job_id=row['job_id'], endpoint_id=row['endpoint_id'],
                                               access=proxytool.PUBLIC_ACCESS, profile=profile, profile_revision=1)
            self.conn.execute('UPDATE results SET observation_id=? WHERE proxy=? AND profile_id=?', (obs, uri, profile))
            self.rows[n] = (row, obs)
        self.conn.commit()

    def test_public_cli_and_both_imports_ignore_foreign_levels(self):
        before = list(self.conn.iterdump())
        args = ['find', *self.flags, '--legacy-output']
        text, err = self.cli(*args, '--lvl', 'hIGH', 'Anonymous')
        self.assertEqual(err, '')
        self.assertEqual(text, '<Proxy DE 0.10s [HTTP: High] 192.0.2.1:8080>\n'
                               '<Proxy NL 0.10s [HTTP: Anonymous] 192.0.2.2:8080>\n')
        data, _ = self.cli(*args, '--level', 'Transparent', '-f', 'JSON')
        row, = json.loads(data)
        self.assertEqual(row['types'], [dict(type='HTTP', level='Transparent')])
        self.assertNotIn('198.51.100.', data)
        row['types'][0]['level'] = 'High'
        forged = json.dumps([row])
        self.assertEqual(self.cli('find', *self.flags, '--lvl', 'High', '-i', '-', data=forged), ('', ''))
        script = self.home / 'queue.py'
        script.write_text('from proxybroker.cli import cli\ncli()\n')
        report, _ = self.cli('run', *self.options, '--judge', self.judge, script,
                             'find', '--types', 'HTTP', '--lvl', 'Transparent', '--data', '-', '-f', 'json', data=forged)
        self.assertEqual(report, data)

        async def check():
            with proxybroker.local_proxybroker(**self.opts, legacy_output=True) as module:
                from proxybroker.api import Broker
                self.assertIs(Broker, module.Broker)
                for broker in (proxybroker.Broker(**self.opts), Broker()):
                    await broker.find(types=[('HTTP', ('High', 'Anonymous')), 'HTTPS'], strict=True,
                                      dnsbl=['zone.invalid'])
                    for label in ('High', 'Anonymous'):
                        item = broker.queue.get_nowait()
                        self.assertEqual(item.types, {'HTTP': label, 'HTTPS': None})
                        self.assertIsNone(item._judge)
                    self.assertIsNone(broker.queue.get_nowait())
                    await broker.find(types={'HTTP': 'High Anonymous'}, data=[row])
                    self.assertIsNone(broker.queue.get_nowait())
                    await broker.find(types=['HTTP'], data=forged)
                    self.assertEqual(broker.queue.get_nowait().types, {'HTTP': None})
                    self.assertIsNone(broker.queue.get_nowait())
        asyncio.run(asyncio.wait_for(check(), 5))
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_parser_and_model_from_release(self):
        parser, _ = pipes.release_reader()
        args = ['find', '--types', 'http', 'https', '--lvl', 'high', 'ANONYMOUS']
        expected = parser.parse_args(args)
        root = Path(os.environ['PROXY_WORKBENCH_TEST_PROXYBROKER_032']) / 'proxybroker-0.3.2/proxybroker'
        if not (root / 'api.py').is_file() or not (root / 'proxy.py').is_file():
            self.skipTest('set the local 0.3.2 source directory to compare the release model')
        ns = {}
        for name, digest in [('api.py', 'b5641840db9373684fa7896c6c2698a6dd95d2e2dbd9937aa64bf407797cdb33'),
                             ('proxy.py', 'dd7da248248f33dec767fd5af3eb9776da7dc668df326938889a482e249d7f3f')]:
            raw = (root / name).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', SyntaxWarning)
                tree = ast.parse(raw)
            tree.body = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                         and n.name in ('_update_types', '__repr__', 'as_json')]
            exec(compile(tree, name, 'exec'), ns)
        with proxybroker.local_proxybroker(**self.opts, legacy_output=True) as mod:
            from proxybroker.cli import create_parser
            parsed = create_parser().parse_args(args)
            self.assertEqual((parsed.types, parsed.anon_lvl), (expected.types, expected.anon_lvl))
            types = ['HTTPS', ('HTTP', parsed.anon_lvl)]
            broker = mod.Broker()
            asyncio.run(broker.find(types=ns['_update_types'](types), limit=1))
            item = broker.queue.get_nowait()
            original = SimpleNamespace(host=item.host, port=item.port, avg_resp_time=item.avg_resp_time,
                                       error_rate=item.error_rate, _geo=item.geo, types={'HTTPS': None, 'HTTP': 'High'})
            self.assertEqual(item.as_json(), ns['as_json'](original))
            self.assertEqual(str(item), ns['__repr__'](original))

    def replace_echo(self, echo, *, mirror=True):
        row, obs = self.rows[1]
        payload = json.dumps(dict(row, anonymity=echo))
        self.conn.execute('UPDATE results SET payload=? WHERE observation_id=?', (payload, obs))
        if mirror:
            self.conn.execute('UPDATE observations SET verdict=? WHERE id=?', (payload, obs))
        self.conn.commit()

    def test_no_missing_stale_or_contradictory_evidence(self):
        row, obs = self.rows[1]
        echo = row['anonymity']

        async def check():
            broker = proxybroker.Broker(**self.opts)

            async def selected(expected=None):
                await broker.find(types=[('HTTP', 'High Anonymous Transparent')], data=[row['proxy']])
                if expected:
                    self.assertEqual(broker.queue.get_nowait().types, {'HTTP': expected})
                self.assertIsNone(broker.queue.get_nowait())
                self.assertTrue(broker.queue.empty())

            await selected('High')
            raw = json.dumps(row).replace('"level":', '"level":"anonymous","level":')
            self.conn.execute('UPDATE results SET payload=? WHERE observation_id=?', (raw, obs))
            self.conn.commit()
            await selected()
            self.replace_echo(self.rows[2][0]['anonymity'], mirror=False)
            await selected()
            for changed in (None, dict(echo, confirmed=False), dict(echo, judge_verified=False),
                            dict(echo, signals=['real_ip']), dict(echo, code='JUDGE_CHALLENGE'),
                            dict(echo, exit_ip=None, confirmed=True), dict(echo, checked_at=row['checked_at'] - 1),
                            dict(echo, checked_at=row['valid_until']), dict(echo, observation=None),
                            *(dict(echo, observation=dict(echo['observation'], **fields)) for fields in
                              (dict(status=407), dict(baseline=False), dict(baseline=1), dict(bytes=0)))):
                self.replace_echo(changed)
                await selected()
            self.replace_echo(echo)
            await selected('High')
            self.conn.execute('UPDATE observations SET finished_at=started_at WHERE id=?', (obs,))
            self.conn.commit()
            await selected()
            self.conn.execute('UPDATE observations SET finished_at=? WHERE id=?', (echo['checked_at'], obs))
            self.conn.commit()
            await selected('High')
            proxytool.record_observation(self.conn, dict(row, checked_at=echo['checked_at']), job_id='new',
                                         endpoint_id=row['endpoint_id'], profile=self.source.profile,
                                         profile_revision=1, access=proxytool.PUBLIC_ACCESS)
            self.conn.commit()
            await selected()
        asyncio.run(asyncio.wait_for(check(), 10))

    def test_cursor_and_pinned_script_track_the_same_observation(self):
        args = ['find', *self.flags, '--page-size', '1']
        levels = ['--lvl', 'High', 'Anonymous']
        page = json.loads(self.cli(*args, *levels)[0])
        self.assertEqual(page['items'][0]['types'], {'HTTP': 'High'})
        args.extend(['--cursor', page['next_cursor']])
        self.cli(*args, '--lvl', 'High', error='invalid_cursor')
        self.assertEqual(json.loads(self.cli(*args, '--level', 'anonymous', 'HIGH')[0])['items'][0]['types'],
                         {'HTTP': 'Anonymous'})
        with proxybroker.local_proxybroker(**self.opts) as mod:
            broker = mod.Broker()
            echo = self.rows[1][0]['anonymity']
            self.replace_echo(dict(echo, observation=dict(echo['observation'], bytes=42)))
            asyncio.run(broker.find(types=[('HTTP', 'High')]))
            self.assertIsNone(broker.queue.get_nowait())
        self.cli(*args, *levels, error='invalid_cursor')

    def test_reject_ambiguous_and_wrong_inputs_without_output(self):
        target = self.home / 'PRIVATE.json'
        for command in (['find', *self.options, '-p', 'HTTP', '--lvl', 'High'],
                        ['find', *self.flags, '--lvl', 'elite'],
                        ['find', *self.flags[:-1], 'HTTPS', '--level', 'High'],
                        ['grab', *self.flags, '--lvl', 'High']):
            self.cli(*command, '-o', target, error='invalid_arguments')
        self.assertFalse(target.exists())

        async def check():
            with proxybroker.local_proxybroker(**self.opts) as mod:
                for broker in (proxybroker.Broker(**self.opts), mod.Broker()):
                    for types in ([('HTTPS', 'High')], [('HTTP', 'High'), 'HTTP'], [('HTTP', ())],
                                  {'HTTP': [None]}, {'HTTP': ['High', 'PRIVATE']}):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_filter$'):
                            await broker.find(types=types)
                        self.assertIsNone(broker.queue.get_nowait())
                    await broker.find(types=[('HTTP', 'Anonymous'), 'HTTPS'], data=[self.rows[1][0]['proxy']])
                    self.assertIsNone(broker.queue.get_nowait())
                other = mod.Broker(judges=[self.judge + '/'])
                await other.find(types=[('HTTP', 'High')])
                self.assertIsNone(other.queue.get_nowait())
        asyncio.run(check())
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.anonymity.judge_url',?)", (self.judge + '/',))
        self.conn.commit()
        self.assertEqual(self.cli('find', *self.options, '--judge', self.judge + '/', '-p', 'HTTP', '--lvl', 'High'),
                         ('', ''))
