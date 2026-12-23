"""Old, unmodified callers on a local export and a real private loopback port."""
import asyncio
import json
import runpy
import select
import socket
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker178 as export
from tests.proxies.own import test_broker_serve168 as vault, test_personal_gateway_limits as private


# No Workbench imports or adapter-specific flags in either legacy program.
QUEUE_SCRIPT = """import asyncio
import sys
from proxybroker import Broker
from proxybroker.api import Broker as ApiBroker
from proxybroker.proxy import Proxy

async def show(queue):
    while True:
        item = await queue.get()
        queue.task_done()
        if item is None:
            break
        assert isinstance(item, Proxy)
        print(item.host, item.port, item.geo.code)

queue = asyncio.Queue(maxsize=1)
assert Broker is ApiBroker
broker = Broker(queue, timeout=8, max_conn=200, max_tries=3, verify_ssl=False)
with open(sys.argv[1]) as addresses:
    jobs = asyncio.gather(broker.find(types=['HTTP', 'HTTPS'], data=addresses, limit=10), show(queue))
    loop = asyncio.get_event_loop()
    loop.run_until_complete(jobs)
loop.run_until_complete(asyncio.gather(broker.grab(countries=['DE'], limit=2), show(queue)))
loop.run_until_complete(queue.join())
broker.stop()
"""

SERVE_SCRIPT = """import asyncio
import sys
from proxybroker import Broker

loop = asyncio.get_event_loop()
broker = Broker(loop=loop)
host, port = '127.0.0.1', int(sys.argv[1])
broker.serve(host, port, 10, types=['HTTP', 'HTTPS'])
try:
    reader, writer = loop.run_until_complete(asyncio.open_connection(host, port))
    assert writer.get_extra_info('peername') == (host, port)
    writer.close()
    loop.run_until_complete(writer.wait_closed())
finally:
    broker.stop()
"""


class LegacyQueues(unittest.TestCase):
    setUp = export.Migration.setUp
    launch = export.Migration.launch
    scope = export.Migration.scope

    def cli(self, *args, error=None):
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', *args]
        done = subprocess.run(cmd, cwd=export.ROOT, capture_output=True, timeout=15, text=True)
        self.assertEqual(done.returncode, 2 if error else 0, done.stderr)
        self.assertNotIn('PRIVATE', done.stdout + done.stderr)
        if error:
            self.assertFalse(done.stdout)
            self.assertEqual(json.loads(done.stderr), dict(error=error))
        else:
            self.assertFalse(done.stderr)
            return done.stdout

    def test_module_level_gather_and_get_event_loop_match_public_commands(self):
        script = self.directory / 'legacy.py'
        script.write_text(QUEUE_SCRIPT, encoding='ascii')
        selected = self.directory / 'addresses.txt'
        selected.write_text('one.invalid:8080\ntwo.invalid:8443\nexpired.invalid:8080\nother.invalid:80\n')
        output = self.launch('--file', self.file, '--confirm-owner', script, selected)
        self.assertEqual(script.read_text(), QUEUE_SCRIPT)
        self.assertEqual(output.splitlines(), ['one.invalid 8080 DE', 'two.invalid 8443 NL',
                                              'one.invalid 8080 DE', 'three.invalid 1080 DE'])
        first = self.cli('find', '--file', self.file, '--types', 'HTTP', 'HTTPS', '--data', selected,
                         '--limit', '10', '--format', 'JSON')
        second = self.cli('grab', '--file', self.file, '-c', 'DE', '-l', '2', '-f', 'Json')
        self.assertEqual(output.splitlines(), ['{host} {port} {country}'.format(**row)
                                              for row in json.loads(first) + json.loads(second)])
        self.assertEqual(self.cli('find', '--file', self.file, '--data', selected, '-f'),
                         'http://one.invalid:8080\nhttps://two.invalid:8443\n')
        self.assertIn('Proxy Workbench', self.cli('-v'))

    def test_no_extra_source_or_supported_looking_network_controls(self):
        args = ('find', '--file', self.file)
        for extra in [('--data', self.file, '-i', self.file), ('--data', self.file, '--data', self.file),
                      ('--data', self.file, '--collection', 'col-owner'), ('--provider', 'PRIVATE'),
                      ('--post',), ('--dnsbl', 'PRIVATE'), ('--timeout', '4')]:
            self.cli(*args, *extra, error='invalid_arguments')
        self.cli(*args, '--data', 'https://PRIVATE.invalid/data', error='invalid_file')

        async def run():
            loop = asyncio.get_running_loop()
            with self.scope() as module:
                for factory, options in [(module.Broker, {}), (proxybroker.Broker, dict(file=self.file))]:
                    broker = factory(None, 8, 200, 3, None, None, False, loop, **options)
                    await broker.grab(limit=1)
                    self.assertIsInstance(broker.queue.get_nowait(), proxybroker.Proxy)
                    self.assertIsNone(broker.queue.get_nowait())
                    for bad in (dict(timeout=7), dict(max_conn=1), dict(max_tries=True), dict(verify_ssl=True),
                                dict(judges=[]), dict(providers=[])):
                        with self.assertRaisesRegex(proxybroker.BrokerError, '^unsupported_mode$'):
                            factory(**options, **bad)
        asyncio.run(run())


class LegacyServer(unittest.TestCase):
    setUp = private.ListenerLimits.setUp
    add = private.ListenerLimits.add
    check = private.ListenerLimits.check
    connect = private.ListenerLimits.connect

    def test_legacy_serve_script_stops_only_its_lease_and_owner_releases_port(self):
        self.connect()
        port = self.listener.port
        script = self.home / 'legacy_server.py'
        script.write_text(SERVE_SCRIPT, encoding='ascii')
        app = SimpleNamespace(personal=self.desk)
        with asyncio.Runner() as runner, proxybroker.local_proxybroker(app=app, port=port, confirm_owner=True) as mod:
            with patch.object(sys, 'argv', [str(script), str(port)]):
                runpy.run_path(str(script), run_name='__main__')
            self.assertEqual(script.read_text(), SERVE_SCRIPT)
            self.assertFalse(asyncio.all_tasks(runner.get_loop()))
            self.assertTrue(self.listener.server.is_serving())
            broker = mod.Broker()
            for args, code in [(dict(limit=0), 'invalid_limit'), (dict(types=['SOCKS5']), 'account_filter_mismatch'),
                               (dict(countries=['DE']), 'account_filter_mismatch'), (dict(max_tries=2), 'unsupported_mode'),
                               (dict(host='0.0.0.0'), 'invalid_listener')]:
                with self.assertRaisesRegex(mod.BrokerError, f'^{code}$'):
                    broker.serve(**args)
            broker.serve(port=port, types='HTTP', limit=1)
        self.assertNotIn('proxybroker', sys.modules)
        self.assertTrue(self.listener.server.is_serving())
        self.desk.handle('disconnect', {})
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', port), timeout=1).close()
        self.resolve.assert_not_awaited()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])

    def test_idle_loop_required_and_scope_releases_monitor_on_script_error(self):
        self.connect()
        app = SimpleNamespace(personal=self.desk)
        with asyncio.Runner() as runner:
            with self.assertRaisesRegex(RuntimeError, 'script exited'), proxybroker.local_proxybroker(
                    app=app, port=self.listener.port, confirm_owner=True) as mod:
                broker = mod.Broker(loop=runner.get_loop())

                async def nested():
                    with self.assertRaisesRegex(mod.BrokerError, '^wrong_loop$'):
                        broker.serve()

                runner.run(nested())
                broker.serve()
                raise RuntimeError('script exited')
            self.assertFalse(asyncio.all_tasks(runner.get_loop()))
            self.assertNotIn('proxybroker', sys.modules)
            self.assertTrue(self.listener.server.is_serving())
            with self.assertRaisesRegex(mod.BrokerError, '^scope_closed$'):
                broker.serve()


@unittest.skipUnless(file_vault.supported(), 'file vault support required')
class TemporaryPort(unittest.TestCase):
    command = vault.Serve.command
    free_port = staticmethod(vault.Serve.free_port)

    def setUp(self):
        with patch.object(vault, 'PASSED', (*vault.PASSED[:2], 'DE', *vault.PASSED[3:])):
            vault.Serve.setUp(self)

    def test_cli_serve_admission_and_expiry(self):
        options = [*self.select, '--host', '127.0.0.1', '--port', str(self.port), '--seconds', '1', '--json']
        self.command(*options, '--limit', '0', error='invalid_limit')
        self.command(*options, '--types', 'SOCKS5', error='account_filter_mismatch')
        self.command(*options, '-c', 'NL', error='account_filter_mismatch')
        self.command(*options, '--backlog', '0', error='invalid_arguments')
        self.command('--list-accounts', '-l', '1', error='invalid_arguments')
        self.assertEqual(self.command(*options, '--types', 'HTTP', 'HTTPS', '-c', 'de', '-l', '10'),
                         dict(address=f'http://127.0.0.1:{self.port}', seconds=1))
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', self.port), timeout=1).close()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
