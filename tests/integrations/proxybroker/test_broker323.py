"""Local migration of 0.3.2 queues, shared pools and listener admission."""
import argparse
import ast
import asyncio
import hashlib
import heapq
import io
import json
import logging
import os
import socket
import subprocess
import sys
import tarfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker178 as files
from tests.integrations.proxybroker import test_broker231 as release
from tests.integrations.proxybroker import test_broker_match185 as collection
from tests.proxies.own import test_broker_serve168 as vault
from tests.integrations.proxybroker import test_broker_serve184 as leases
from tests.project import test_brokercli210 as commands
from tests.integrations.proxybroker import test_brokerjudge220 as echoes
from tests.integrations.proxybroker import test_livebroker215 as upstream

POOL_APP = files.APP.with_name('pool_app.py')
CLIENTS = {
    'find_and_use.py': 'b6cced2fc3a9d080f9c681bc4cb4153515f860f2cdd909178277719ffc69b133',
    'proxy_smtp_port.py': '9ab6326bd642cb43328b8865855916072c4a1dc012af2ac23b0879b5e08b843b',
}


def release_client(name):
    source = (Path(upstream.EXAMPLES) / name).read_bytes()
    if hashlib.sha256(source).hexdigest() != CLIENTS[name]:
        raise AssertionError('unexpected 0.3.2 client')
    return source


def release_pool():
    # Digest-check the source distribution before executing only the original
    # local allocation logic. Never load the upstream network server or updater.
    if not upstream.EXAMPLES or not (path := Path(upstream.EXAMPLES) / 'release.tar.gz').is_file():
        raise unittest.SkipTest('set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to local sources including release.tar.gz')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'a358533b8dc56c4500b54d8786c998e75687ff21843e6672e6b1409c867a9350':
        raise AssertionError('unexpected 0.3.2 release')
    with (tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as archive,
          archive.extractfile('proxybroker-0.3.2/proxybroker/server.py') as stream):
        tree = ast.parse(stream.read())
    tree.body = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ProxyPool']
    namespace = {'log': logging.getLogger(__name__), 'heapq': heapq, 'NoProxyError': proxybroker.NoProxyError}
    exec(compile(tree, 'server.py', 'exec'), namespace)  # noqa: S102 - digest-pinned pool class only
    return namespace['ProxyPool']


class Pool(unittest.TestCase):
    setUp = files.Migration.setUp
    launch = files.Migration.launch
    scope = files.Migration.scope

    @unittest.skipUnless(upstream.EXAMPLES, 'set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to tagged examples')
    def test_unedited_public_settings_and_smtp_stop_before_use(self):
        for name in CLIENTS:
            path = self.directory / name
            path.write_bytes(release_client(name))
            result = subprocess.run(
                [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', 'run',
                 '--file', self.file, '--confirm-owner', path],
                capture_output=True, text=True, timeout=15, cwd=self.directory, check=False,
                env={**os.environ, 'PYTHONPATH': os.pathsep.join((str(files.ROOT), os.environ['PYTHONPATH']))})
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, '')
            # Python 3.14 also warns about the release client's return in finally.
            self.assertNotIn('Traceback', result.stderr)
            self.assertEqual(json.loads(result.stderr.splitlines()[-1]), {'error': 'unsupported_mode'})
            self.assertFalse((self.directory / 'proxies.txt').exists())

    def test_example_standalone_guard_and_original_asyncio_signature(self):
        self.assertEqual(self.launch('--file', self.file, '--confirm-owner', POOL_APP).splitlines(),
                         ['http http://one.invalid:8080', 'https https://two.invalid:8443'])
        direct = subprocess.run([sys.executable, '-B', POOL_APP], capture_output=True, timeout=10, check=False)
        self.assertIn(b'proxybroker run', direct.stderr)
        script = self.directory / 'pool.py'
        script.write_text('''import asyncio
import sys
from asyncio import Queue, gather
from proxybroker import Broker, ProxyPool
from proxybroker.server import ProxyPool as ServerPool
from proxybroker.errors import NoProxyError

loop = asyncio.get_event_loop()
queue = Queue(maxsize=1, loop=loop)
assert isinstance(queue, asyncio.Queue)
assert sys.modules['asyncio'].Queue is not Queue
assert ServerPool is ProxyPool
pool = ProxyPool(queue)
broker = Broker(queue=queue, loop=loop)
async def consume():
    p = await pool.get(scheme='http')
    print(p.uri)
    try:
        await pool.get('HTTP')
    except NoProxyError:
        print('exhausted')
    pool.put(p)
    assert await pool.get('HTTP') is p
loop.run_until_complete(gather(broker.find(types=['HTTP'], limit=1), consume(), loop=loop))
loop.run_until_complete(queue.join())
''')
        self.assertEqual(self.launch('--file', self.file, '--confirm-owner', script),
                         'http://one.invalid:8080\nexhausted\n')
        script.write_text('import asyncio\nother = asyncio.new_event_loop()\n'
                          'try: asyncio.Queue(loop=other)\nfinally: other.close()\n')
        self.launch('--file', self.file, '--confirm-owner', script, error='wrong_loop')

    def test_one_marker_multiple_borrowers_freshness_and_no_injection(self):
        async def run():
            with self.scope() as module:
                from proxybroker.errors import NoProxyError
                for library, kwargs in ((module, {}), (proxybroker, {'file': self.file})):
                    broker = library.Broker(asyncio.Queue(1), **kwargs)
                    pool = library.ProxyPool(broker.queue)
                    with self.assertRaisesRegex(proxybroker.BrokerError, 'invalid_filter'):
                        await pool.get('smtp')
                    result = await asyncio.gather(broker.find(types=['HTTP', 'HTTPS']),
                                                  *[pool.get('http') for _ in range(4)], return_exceptions=True)
                    self.assertIsNone(result[0])
                    a, b = result[1:3]
                    self.assertEqual((a.host, b.host), ('one.invalid', 'four.invalid'))
                    self.assertTrue(all(isinstance(exc, NoProxyError) for exc in result[3:]))
                    await broker.queue.join()
                    with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_proxy$'):
                        pool.put(replace(a))
                    pool.put(a)
                    with self.assertRaisesRegex(proxybroker.BrokerError, '^invalid_proxy$'):
                        pool.put(a)
                    self.assertIs(await pool.get('HTTP'), a)
                    pool.put(a)
                    with patch.object(proxybroker.time, 'time', return_value=a.valid_until):
                        pool.put(b)
                        for scheme in ('HTTP', 'https'):
                            with self.assertRaises(NoProxyError):
                                await pool.get(scheme)
                    if library is module:
                        cached = pool
            with self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'):
                await cached.get('https')
        asyncio.run(asyncio.wait_for(run(), 5))
        for name in ('proxybroker', 'proxybroker.errors', 'proxybroker.server'):
            self.assertNotIn(name, sys.modules)

    def test_script_loop_and_imports_stay_local_on_success_and_failure(self):
        script = self.directory / 'host.py'
        args = ['run', '--file', str(self.file), '--confirm-owner', str(script)]
        original = (asyncio.Queue, asyncio.gather)
        with asyncio.Runner() as host:
            for fail in (False, True):
                script.write_text('''import asyncio
from proxybroker import Broker, ProxyPool
async def main():
    broker = Broker()
    pool = ProxyPool(broker._proxies)
    await broker.grab(limit=1)
    assert (await pool.get('http')).host == 'one.invalid'
asyncio.run(main())
''' + ('raise RuntimeError("script stopped")' if fail else ''))
                if fail:
                    with self.assertRaisesRegex(RuntimeError, 'script stopped'):
                        proxybroker.main(args)
                else:
                    self.assertEqual(proxybroker.main(args), 0)
                self.assertIs(asyncio.get_event_loop(), host.get_loop())
                self.assertFalse(asyncio.all_tasks(host.get_loop()))
                self.assertEqual((asyncio.Queue, asyncio.gather), original)
                self.assertNotIn('proxybroker.server', sys.modules)

    def test_bounded_queue_cancelled_reader_and_invalid_limits(self):
        async def run():
            broker = proxybroker.Broker(file=self.file)
            for args in ((True,), (1, float('nan')), (2, .4, 0)):
                with self.assertRaisesRegex(proxybroker.BrokerError, 'invalid_limits'):
                    proxybroker.ProxyPool(broker.queue, *args)
            await broker.grab()
            queue = asyncio.Queue(maxsize=1)
            pool = proxybroker.ProxyPool(queue)
            row = broker.queue.get_nowait()
            queue.put_nowait(row)
            task = asyncio.create_task(pool.get('HTTP'))
            await queue.join()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            queue.put_nowait(None)
            self.assertIs(await pool.get('HTTP'), row)
            await queue.join()
        asyncio.run(asyncio.wait_for(run(), 5))


class AgainstRelease(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = commands.QueuePrefix.cli

    def test_explicit_flag_gaps_against_the_032_parser(self):
        def commands_and_flags(parser):
            children = next(a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction))
            for name in ('root', 'find', 'grab', 'serve'):
                command = parser if name == 'root' else children[name]
                yield name, {opt for action in command._actions for opt in action.option_strings}

        original, _ = release.release_reader()
        current = dict(commands_and_flags(proxybroker._parser()))
        gaps = {name: flags - current[name] for name, flags in commands_and_flags(original)}
        self.assertEqual(gaps, {'root': set(), 'find': set(), 'grab': set(),
                                'serve': {'--lvl', '--dnsbl'}})

    def test_same_client_and_reuse_thresholds_as_original_032_pool(self):
        upstream_pool = release_pool()

        async def exercise(factory, minimum, rate, speed):
            q = asyncio.Queue()
            broker = proxybroker.Broker(q, source=self.source, confirm_owner=True)
            await broker.find(types=['HTTP'], strict=True, data=['192.0.2.1:8080', '192.0.2.2:8080'])
            pool = factory(q, minimum, rate, speed)
            first, second = await pool.get('http'), await pool.get('HTTP')
            self.assertEqual(first.stat['requests'], 2)
            pool.put(first)
            pool.put(second)
            try:
                return (await pool.get('http')).host
            except proxybroker.NoProxyError:
                return None

        async def run():
            for minimum, rate, seconds, expected in ((2, 0, .098, '192.0.2.2'), (2, .5, .097, None),
                                                       (3, .5, .01, '192.0.2.2')):
                for factory in (upstream_pool, proxybroker.ProxyPool):
                    self.assertEqual(await exercise(factory, minimum, rate, seconds), expected)
            broker = proxybroker.Broker(source=self.source, confirm_owner=True)
            await broker.find(types=['HTTP'], strict=True, limit=1)
            proxy = broker.queue.get_nowait()
            for factory in (upstream_pool, proxybroker.ProxyPool):
                q = asyncio.Queue()
                q.put_nowait(replace(proxy, _counts=(4, 3)))
                q.put_nowait(replace(proxy, _counts=(4, 2)))
                q.put_nowait(None)
                pool = factory(q, min_req_proxy=4, max_error_rate=.5)
                failed, boundary = await pool.get('http'), await pool.get('http')
                pool.put(failed)
                pool.put(boundary)
                self.assertIs(await pool.get('http'), boundary)
                with self.assertRaises(proxybroker.NoProxyError):
                    await pool.get('http')
                await q.join()
        asyncio.run(asyncio.wait_for(run(), 5))

    def test_original_find_arguments_with_a_pinned_directory(self):
        wanted = self.home / 'wanted.txt'
        wanted.write_text('192.0.2.1:8080\n192.0.2.3:8080\n192.0.2.6:8080\n')
        flags = ['find', '--types', 'HTTP', 'HTTPS', '-s', '--data', wanted, '-f', 'json']
        source = ['--workbench-data', *self.options[1:]]
        out, err = self.cli(*flags, *source)
        self.assertEqual(err, '')
        self.assertEqual([row['host'] for row in json.loads(out)], ['192.0.2.1'])
        self.assertEqual(self.cli(*flags, *source, '-i', wanted, error='invalid_arguments')[0], '')
        self.cli(*flags, *source, '--workbench-data', self.home, error='invalid_arguments')
        self.cli(*flags, *source, '--file', wanted, error='invalid_arguments')


@unittest.skipUnless(upstream.EXAMPLES, 'set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to tagged examples')
class ReleaseClient(unittest.TestCase):
    def serve(self, server):
        self.peers.append(server)
        echoes.SavedJudge.serve(self, server)

    def test_find_and_use_original_client_with_local_lists_and_two_real_transfers(self):
        self.peers = []
        echoes.SavedJudge.setUp(self)
        requests = []
        for server in self.peers:
            server.calls = requests
        for uri in self.uris:
            self.conn.execute('INSERT OR REPLACE INTO candidate_meta(proxy,country) VALUES (?,?)', (uri, 'DE'))
        self.conn.commit()
        path = self.home / 'find_and_use.py'
        original = release_client(path.name)
        provider = self.home / 'endpoints.list'
        provider.write_text('\n'.join(self.uris) + '\n')
        # Change only the three network-dependent lists. Keep every import,
        # coroutine, queue constructor, gather(), level and pool operation.
        settings = {'providers': [str(provider)], 'judges': [self.judge], 'urls': [self.service, self.service]}
        lines = original.decode().splitlines(keepends=True)
        for node in ast.walk(ast.parse(original)):
            if isinstance(node, ast.Assign) and (name := getattr(node.targets[0], 'id', '')) in settings:
                lines[node.lineno-1:node.end_lineno] = [
                    f'    {name} = {settings.pop(name)!r}\n', *['\n'] * (node.end_lineno - node.lineno)]
        self.assertEqual(settings, {})
        path.write_text(''.join(lines))
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', 'run', *self.options, path]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=20, cwd=files.ROOT, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count('Content: OK'), 2, result.stdout)
        self.assertEqual(requests, [self.service, self.service])
        self.assertNotIn('Traceback', result.stderr)


class LeaseFilters(unittest.IsolatedAsyncioTestCase):
    setUp = leases.ScopedServe.setUp
    tearDown = leases.ScopedServe.tearDown
    add = leases.ScopedServe.add
    connect = leases.ScopedServe.connect
    check = leases.ScopedServe.check
    scope = leases.ScopedServe.scope
    marker = leases.ScopedServe.marker

    async def test_native_lease_rejects_replaced_listener_during_address_read(self):
        def rebind():
            self.desk.handle('disconnect', {})
            with self.desk.lock:
                self.desk._open_listener(list(self.desk._items()), {'confirm': True}, port=self.port)

        async def change_owner(data):
            await asyncio.to_thread(rebind)
            return data

        broker = proxybroker.Broker(self.queue, app=self.app)
        pair = ('private.invalid', self.upstream.getsockname()[1])
        with (patch.object(proxybroker, '_async_input', change_owner),
              self.assertRaisesRegex(proxybroker.BrokerError, '^gateway_changed$')):
            await asyncio.wait_for(broker.serve(port=self.port, data=[pair]), 5)
        await self.marker()
        self.assertIsNot(self.listener, self.desk.listener)
        self.assertTrue(self.desk.listener.server.is_serving())

    async def test_list_and_strict_own_account_no_checks_and_single_marker(self):
        provider = self.home / 'proxy.list'
        entry = f'private.invalid:{self.upstream.getsockname()[1]}\n'
        provider.write_text(entry)
        with self.scope() as module:
            for broker in (module.Broker(self.queue, providers=[provider]),
                           proxybroker.Broker(self.queue, app=self.app, providers=[provider])):
                for extra in ({'types': ['HTTP', 'HTTPS'], 'strict': True},
                              {'types': ['HTTP'], 'data': [('other.invalid', 1)]}):
                    with self.assertRaisesRegex(proxybroker.BrokerError, '^account_filter_mismatch$'):
                        await broker.serve(port=self.port, **extra)
                    await self.marker()
                task = asyncio.create_task(broker.serve(port=self.port, types=['HTTP'], strict=True,
                                                        data=io.StringIO(entry)))
                lease = await self.queue.get()
                self.queue.task_done()
                self.assertTrue(lease.active)
                lease.close()
                self.assertEqual(await task, 'stopped')
                await self.marker()


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class Listener(unittest.TestCase):
    setUp = vault.Serve.setUp
    free_port = staticmethod(vault.Serve.free_port)

    def test_legacy_data_provider_and_strict_before_bind(self):
        addresses = self.data / 'owner.txt'
        entry = f'private.invalid:{self.upstream.getsockname()[1]}\n'
        addresses.write_text(entry)
        provider = self.data / 'current.list'
        provider.write_text(entry)
        args = ['--provider', provider, 'serve', '--workbench-data', self.data, '--passphrase-stdin', *self.select,
                '--seconds', '1', '--json', '--types', 'http', '-s']

        def invoke(*extra, error=None):
            port = self.upstream.getsockname()[1] if error else 0
            cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', *args, '--port', str(port), *extra]
            done = subprocess.run(cmd, input=vault.PASSWORD+'\n', capture_output=True, text=True,
                                  cwd=files.ROOT, timeout=15, check=False)
            self.assertEqual(done.returncode, 2 if error else 0, done.stderr)
            self.assertNotIn('private.invalid', done.stdout + done.stderr)
            self.assertNotIn(vault.PASSWORD, done.stdout + done.stderr)
            if error:
                self.assertEqual(json.loads(done.stderr), {'error': error})
                self.assertFalse(done.stdout)
                return
            address = json.loads(done.stdout)['address']
            self.assertRegex(address, r'^http://127\.0\.0\.1:[1-9][0-9]{0,4}$')
            bound_port = int(address.rsplit(':', 1)[1])
            self.assertIn('loopback listener ready', done.stderr)
            self.assertIn('loopback listener stopped', done.stderr)
            with self.assertRaises(OSError):
                socket.create_connection(('127.0.0.1', bound_port), timeout=1).close()

        invoke('--data', '-', error='invalid_arguments')
        invoke('-ssl', '1', error='invalid_arguments')
        invoke('--data', addresses, '-i', addresses, error='invalid_arguments')
        addresses.write_text('foreign.invalid:8080\n')
        invoke('--data', addresses, error='account_filter_mismatch')
        addresses.write_text(entry)
        provider.write_text('foreign.invalid:8080\n')
        invoke('--data', addresses, error='account_filter_mismatch')
        provider.write_text(entry)
        invoke('--data', addresses, '--log', 'INFO')
