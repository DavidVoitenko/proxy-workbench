"""ProxyBroker 0.3.2 saved queues and CLI agree on the same recorded transfers."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import logging
import unittest

from proxy_workbench import __main__
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker_match185 as collection
from tests.project import test_brokercli210 as commands


class SavedCommands(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = collection.StrictTypes.cli

    def test_command_prefix_stdin_and_old_queue_use_same_measurements_and_bytes(self):
        west, east = self.home / 'west.txt', self.home / 'east.list'
        west.write_text('192.0.2.1:8080\n192.0.2.3:8080\n')
        east.write_text('192.0.2.2:8080\n192.0.2.6:8080\n')
        data = ''.join(f'192.0.2.{n}:8080\n' for n in range(1, 8))
        target = self.home / 'output.json'
        out, err = commands.QueuePrefix.cli(
            self, '--log', 'DEBUG', '-t8', '--max-conn', '200', '--max-tries', '3',
            '--provider', west, '--provider', east, 'find', *self.options, '--verified-types',
            '--legacy-output', '--types', 'https', '-c', 'DE', 'NL', '-l', '10', '-i', '-',
            '-f', 'JSON', '-o', target, '--show-stats', data=data)
        self.assertEqual(out, '')
        debug, info, stats = err.splitlines()
        self.assertIn(' - DEBUG - proxybroker - find source: private collection', debug)
        self.assertIn(' - INFO - proxybroker - find: selected 2', info)
        self.assertNotIn('192.0.2.', err)
        self.assertEqual(json.loads(stats), dict(selected=2, by_country={'DE': 1, 'NL': 1},
                                                 by_scheme={'http': 2}, with_latency=2))
        script = self.home / 'consumer.py'
        script.write_text("""import asyncio
import sys
from proxybroker.api import Broker
from proxybroker.proxy import Proxy

async def report():
    q = asyncio.Queue(maxsize=1)
    loop = asyncio.get_running_loop()
    broker = Broker(q, loop=loop, max_concurrent_conn=200, attempts_conn=3)
    async def consume():
        while True:
            proxy = await q.get()
            q.task_done()
            if proxy is None:
                return
            assert isinstance(proxy, Proxy)
            assert proxy.schemes == ('HTTPS',) and proxy.avgRespTime == proxy.avg_resp_time
            assert proxy.geo.region_code is proxy.geo.region_name is proxy.geo.city_name is None
            print(proxy.host, proxy.geo.code)
    await asyncio.gather(broker.find(types=['HTTPS'], countries=['DE', 'NL'], limit=10,
                                     outfile=sys.argv[1], format='json'), consume())
    assert q.empty()
    await q.join()
    await asyncio.gather(broker.grab(countries=['ZZ'], limit=1), consume())
    assert q.empty()
    await q.join()
asyncio.run(report())
""")
        run = commands.QueuePrefix.cli(self, 'run', *self.options, '--verified-types', '--legacy-output',
                                       script, self.home / 'queue.json')
        self.assertEqual(run, ('192.0.2.1 DE\n192.0.2.2 NL\n', ''))
        raw = target.read_bytes()
        self.assertEqual(raw, (self.home / 'queue.json').read_bytes())
        items = json.loads(raw)
        self.assertEqual([i['host'] for i in items], ['192.0.2.1', '192.0.2.2'])
        self.assertTrue(all(i['types'] == [dict(type='HTTPS', level='')] for i in items))
        self.assertEqual(raw.decode(), '[\n' + ',\n'.join(map(json.dumps, items)) + '\n]')
        self.assertEqual(self.cli('grab', '--legacy-output', '-c', 'ZZ', '-f', 'json'), '[\n\n]')
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_verified_mode_pins_cursor_and_checks_source_and_evidence(self):
        opts = ['--types', 'HTTPS', '--page-size', '1']
        page = json.loads(self.cli('find', '--verified-types', *opts))
        self.assertEqual(page['items'][0]['host'], '192.0.2.1')
        opts += ['--cursor', page['next_cursor']]
        self.cli('grab', *opts, error='invalid_cursor')
        second = json.loads(self.cli('grab', '--verified-types', *opts))
        self.assertEqual(second['items'][0]['host'], '192.0.2.2')
        self.assertIsNone(second['next_cursor'])
        self.cli('grab', '--verified-types', '--types', 'SOCKS5H', error='unsupported_mode')
        self.assertEqual(self.cli('find', '--verified-types', '-s', '--types', 'HTTP', 'HTTPS', '-f', 'txt'),
                         '192.0.2.1:8080\n192.0.2.2:8080\n')
        empty = self.home / 'empty.json'
        empty.write_text('[]')
        commands.QueuePrefix.cli(self, 'find', '--file', empty, '--verified-types', error='unsupported_mode')

    def test_levels_are_per_call_and_unsupported_switches_never_write(self):
        root = logging.getLogger()
        previous = root.level, root.handlers[:]
        for level, messages in (('NOTSET', ['DEBUG', 'WARNING', 'INFO']), ('DEBUG', ['DEBUG', 'WARNING', 'INFO']),
                                ('INFO', ['WARNING', 'INFO']), ('WARNING', ['WARNING']), ('ERROR', []),
                                ('CRITICAL', []), (None, ['WARNING'])):
            args = ['grab', '--log', level] if level else ['--log', 'grab']
            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                self.assertEqual(__main__.main(['proxybroker', *args, *self.options, '-c', 'ZZ']), 0)
            self.assertEqual(out.getvalue(), '')
            self.assertEqual([line.split(' - ')[1] for line in err.getvalue().splitlines()], messages)
            self.assertEqual((root.level, root.handlers), previous)
        target = self.home / 'never.json'
        for flags in (['-ssl', '1'], ['-ssl1'], ['-ssl=1'], ['--verify-ssl'], ['--judge', 'PRIVATE'], ['--dnsbl', 'PRIVATE'],
                      ['--lvl', 'High'], ['--post'], ['--log', 'PRIVATE'], ['--log=INFO', '--log=DEBUG']):
            self.cli('find', '--types', 'HTTP', '-o', str(target), *flags, error='invalid_arguments')
            self.assertFalse(target.exists())

    def test_constructor_and_eof_after_bad_filters(self):
        async def run():
            with proxybroker.local_proxybroker(source=self.source, confirm_owner=True, verified_types=True) as mod:
                options = dict(source=self.source, confirm_owner=True)
                for factory, setup in ((mod.Broker, {}), (proxybroker.Broker, options)):
                    for invalid in (dict(max_concurrent_conn=1), dict(attempts_conn=True),
                                    dict(max_conn=1, max_concurrent_conn=200), dict(attempts_conn=3, max_tries=2)):
                        with self.assertRaisesRegex(proxybroker.BrokerError, 'unsupported_mode'):
                            factory(**setup, **invalid)
                    broker = factory(**setup, max_concurrent_conn=200, attempts_conn=3)
                    with self.assertRaisesRegex(proxybroker.BrokerError, 'unsupported_mode'):
                        await broker.find(types=['HTTP'], post=True)
                    self.assertIsNone(broker.queue.get_nowait())
                    self.assertTrue(broker.queue.empty())
                    await broker.find(types=['SOCKS5'], strict=True)
                    self.assertEqual(broker.queue.get_nowait().schemes, ('HTTP', 'HTTPS'))
                    self.assertIsNone(broker.queue.get_nowait())
                    self.assertTrue(broker.queue.empty())
        asyncio.run(run())
