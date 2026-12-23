"""Use the original DNSBL list against one local scan with a fake resolver."""
import asyncio
import json
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import reputation
from tests.integrations.proxybroker import test_brokerjudge220 as echo


class SavedDNSBL(unittest.TestCase):
    cli = echo.SavedJudge.cli
    serve = echo.SavedJudge.serve
    zones = ['private.example', 'second.invalid']

    def setUp(self):
        # Keep the actual scan, observation writer, profile digest and loopback GETs.
        main = __main__.main
        extra = ['--dnsbl', '--dnsbl-zone', self.zones[0], '--dnsbl-zone', self.zones[1]]
        with patch.object(__main__, 'main', side_effect=lambda args: main([*args, *extra])), \
                patch.object(reputation, '_lookup_dnsbl', return_value=[]) as resolver:
            echo.SavedJudge.setUp(self)
        self.assertEqual(resolver.await_count, 6)
        self.enterContext(patch.object(reputation, '_lookup_dnsbl', side_effect=AssertionError('unexpected lookup')))
        self.uri = self.uris[0]
        raw, self.obs = self.conn.execute('SELECT payload, observation_id FROM results WHERE proxy=?',
                                           (self.uri,)).fetchone()
        self.row = json.loads(raw)
        self.report = self.row['reputation']
        self.assertEqual(self.report['status'], 'clean')
        self.assertTrue(self.obs)
        self.opts = dict(source=self.source, confirm_owner=True)

    def test_cli_and_original_script(self):
        before = list(self.conn.iterdump())
        out, err = self.cli('find', *self.options, '--dnsbl', 'PRIVATE.EXAMPLE.', self.zones[1],
                            '--judge', self.judge, '--strict', '-p', 'HTTP', '--show-stats', '-f', 'JSON')
        self.assertEqual({row['port'] for row in json.loads(out)}, {int(x.rsplit(':', 1)[1]) for x in self.uris[:2]})
        self.assertNotIn('second.invalid', out + err)
        self.assertEqual(json.loads(err)['selected'], 2)
        self.assertEqual(self.cli('find', *self.options, '--dnsbl', *self.zones, '--dnsbl', 'unknown.invalid'), ('', ''))
        script = self.home / 'old.py'
        script.write_text(f"""import asyncio
from proxybroker.api import Broker
async def run():
    b = Broker()
    await b.find(['HTTP'], [{self.uri!r}], None, False, True, {self.zones!r}, 1)
    p = await b.queue.get()
    print(p.uri)
    assert p.types == {{'HTTP': None}} and p._dnsbl is None
    assert await b.queue.get() is None and b.queue.empty()
asyncio.run(run())
""")
        self.assertEqual(self.cli('run', *self.options, script), (self.uri + '\n', ''))
        self.assertEqual(before, list(self.conn.iterdump()))

    def replace_report(self, report, *, mirror=True):
        raw = json.dumps(dict(self.row, reputation=report))
        self.conn.execute('UPDATE results SET payload=? WHERE proxy=?', (raw, self.uri))
        if mirror:
            self.conn.execute('UPDATE observations SET verdict=? WHERE id=?', (raw, self.obs))
        self.conn.commit()

    def test_require_current_transfer_and_all_clear_zones(self):
        report = self.report
        first, second = report['dnsbl']
        malformed = (None, dict(report, status='unknown'), dict(report, status='listed'),
                     dict(report, error='DNSBL_ERROR'), dict(report, policy_digest='other'),
                     dict(report, checked_at=True), dict(report, checked_at=time.time() - 1000),
                     dict(report, checked_at=self.row['checked_at'] + .01),
                     *(dict(report, dnsbl=answers) for answers in ([], [first], [first, first], [first, None])),
                     *(dict(report, dnsbl=[first, dict(second, **fields)]) for fields in (
                         dict(status='listed'), dict(status='unknown'), dict(queried=False), dict(queried=1),
                         dict(address='127.0.0.2'), dict(error='DNSBL_QUOTA'), dict(zone='other.invalid'))))

        async def run():
            broker = proxybroker.Broker(**self.opts)
            async def find(expected):
                await broker.find(data=[self.uri], dnsbl=[self.zones[0]])
                if expected:
                    item = broker.queue.get_nowait()
                    self.assertEqual(item.uri, self.uri)
                    self.assertIsNone(item._dnsbl)
                    self.assertLessEqual(item.valid_until, report['checked_at'] + 900)
                self.assertIsNone(broker.queue.get_nowait())
                self.assertTrue(broker.queue.empty())
            await find(True)
            for changed in malformed:
                with self.subTest(changed=changed):
                    self.replace_report(changed)
                    await find(False)
            self.replace_report(report, mirror=False)
            await find(False)
            self.replace_report(report)
            await find(True)
            self.conn.execute('UPDATE results SET observation_id=NULL WHERE proxy=?', (self.uri,))
            self.conn.commit()
            await find(False)
        asyncio.run(run())

    def test_cursor_and_launch_pin_filter_and_observation(self):
        page = [*self.options, '--page-size', '1']
        first = json.loads(self.cli('find', *page, '--dnsbl', *self.zones)[0])
        cursor = first['next_cursor']
        self.assertTrue(cursor)
        rest = [*page, '--cursor', cursor]
        self.cli('find', *rest, error='invalid_cursor')
        self.cli('find', *rest, '--dnsbl', self.zones[0], error='invalid_cursor')

        async def run():
            broker = proxybroker.Broker(**self.opts)
            await broker.find(dnsbl=self.zones[::-1], page_size=1, cursor=cursor)
            self.assertNotEqual(broker.queue.get_nowait().port, first['items'][0]['port'])
            self.assertIsNone(broker.queue.get_nowait())
            with proxybroker.local_proxybroker(**self.opts) as module:
                legacy = module.Broker()
                # A second, otherwise valid saved answer cannot expand launch approval.
                self.replace_report(dict(self.report, checked_at=self.report['checked_at'] - 1))
                await legacy.find(dnsbl=self.zones, data=[self.uri])
                self.assertIsNone(legacy.queue.get_nowait())
                self.assertTrue(legacy.queue.empty())
            await broker.find(dnsbl=self.zones, data=[self.uri], sort='speed')
            self.assertEqual(broker.queue.get_nowait().uri, self.uri)
            self.assertIsNone(broker.queue.get_nowait())
        asyncio.run(run())
        self.cli('find', *rest, '--dnsbl', *self.zones, error='invalid_cursor')

    def test_invalid_modes_filters_and_profile(self):
        path = self.home / 'never.json'
        for value in ('PRIVATE', 'http://PRIVATE.example', 'user@PRIVATE.example', 'PRIVATE..example',
                      'PRIVATE.example..', '.PRIVATE.example', 'PRIVATE.example\n', '127.0.0.1'):
            self.cli('find', *self.options, '--dnsbl', value, '-o', path, error='invalid_arguments')
        self.assertFalse(path.exists())
        self.cli('find', '--file', path, '--dnsbl', *self.zones, error='unsupported_mode')
        self.cli('find', *self.options[:-1], '--dnsbl', *self.zones, error='owner_confirmation_required')
        self.cli('grab', *self.options, '--dnsbl', *self.zones, error='invalid_arguments')
        self.cli('find', *self.options, '--dnsbl', *self.zones, '--profile-revision', '2', error='scope_unavailable')

        async def run():
            with proxybroker.local_proxybroker(**self.opts) as module:
                for broker in (module.Broker(), proxybroker.Broker(**self.opts)):
                    with self.assertRaisesRegex(proxybroker.BrokerError, '^unsupported_mode$'):
                        await broker.grab(dnsbl=self.zones)
                    self.assertIsNone(broker.queue.get_nowait())
                    for bad in (True, [], ['PRIVATE'], [1], self.zones * 7):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_filter$'):
                            await broker.find(dnsbl=bad)
                        self.assertIsNone(broker.queue.get_nowait())
                        self.assertTrue(broker.queue.empty())
        asyncio.run(run())
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.reputation.dnsbl_enabled',0)")
        self.conn.commit()
        self.assertEqual(self.cli('find', *self.options, '--dnsbl', *self.zones), ('', ''))
