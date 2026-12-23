"""Saved-result compatibility with the pinned ProxyBroker 0.3.2 release."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest

from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker178 as files, test_broker_match185 as collection
from tests.proxies.own import test_personal_gateway_limits as personal


class LegacyRecords(unittest.TestCase):
    setUp = collection.StrictTypes.setUp
    add = collection.StrictTypes.add
    cli = collection.StrictTypes.cli

    def test_selected_evidence_and_queue_shape_agree_with_cli(self):
        opts = ['--legacy-output', '--types', 'HTTP', 'HTTPS', '-s', '-c', 'DE', '-l', '10']
        row, = json.loads(self.cli('find', *opts, '-t', '8', '-f', 'json'))
        self.assertEqual(row, dict(host='192.0.2.1', port=8080, avg_resp_time=.099, error_rate=0,
                                  geo=dict(country=dict(code='DE', name='Germany'),
                                           region=dict(code=None, name=None), city=None),
                                  types=[dict(type='HTTP', level=''), dict(type='HTTPS', level='')]))
        text = '<Proxy DE 0.10s [HTTP, HTTPS] 192.0.2.1:8080>'
        self.assertEqual(self.cli('find', *opts), text + '\n')
        self.assertEqual(self.cli('find', *opts, '-f', 'text'), 'http://192.0.2.1:8080\n')
        self.assertEqual(self.cli('find', *opts, '-f', 'txt'), '192.0.2.1:8080\n')
        self.cli('find', *opts, '--lvl', 'High', error='invalid_arguments')
        self.cli('find', *opts, '--timeout', '8', '-t8', error='invalid_arguments')
        self.cli('grab', '-t4', error='invalid_arguments')

        async def run():
            with proxybroker.local_proxybroker(source=self.source, confirm_owner=True, legacy_output=True) as mod:
                broker = mod.Broker()
                for extra in ({}, {'outfile': self.home / 'report.json', 'format': 'json'}):
                    await broker.find(types=['HTTPS', ('HTTP', None)], countries=['DE'], strict=True, **extra)
                    proxy = broker.queue.get_nowait()
                    self.assertIsNone(broker.queue.get_nowait())
                    self.assertEqual((proxy.as_json(), str(proxy), repr(proxy)), (row, text, text))
                    self.assertEqual(proxy.uri, 'http://192.0.2.1:8080')
                self.assertEqual(json.loads((self.home / 'report.json').read_text()), [row])
        asyncio.run(run())
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def test_missing_values_and_scope_restrictions(self):
        fresh = self.home / 'fresh.json'
        fresh.write_text(json.dumps([dict(proxy='https://owner.invalid:8443', country=None,
                                          checked_at=self.now - 2, valid_until=self.now + 80,
                                          min_target_reliability=1, latency_ms=None)]))
        with proxybroker.local_proxybroker(file=fresh, confirm_owner=True, legacy_output=True) as mod:
            broker = mod.Broker()
            asyncio.run(broker.grab())
            row = broker.queue.get_nowait()
            self.assertEqual(str(row), '<Proxy ? ? [HTTPS] owner.invalid:8443>')
            for name in ('error_rate', 'avg_resp_time'):
                self.assertIsNone(row.as_json()[name])
        for options in (dict(file=fresh, legacy_output=1), dict(app=object(), port=8888, legacy_output=True)):
            with self.assertRaisesRegex(proxybroker.BrokerError, 'unsupported_mode'):
                with proxybroker.local_proxybroker(confirm_owner=True, **options):
                    self.fail()


# Original sources stay outside the checkout. Verify each file before executing
# even a local copy. No download, dependency installation or upstream import.
EXAMPLES = os.getenv('PROXY_WORKBENCH_TEST_PROXYBROKER_032')
DIGESTS = {
    'basic.py': 'faa30fdb9757e9b194fc742339f1535fc46b1a2452af5532acd49ffea7b3a5e0',
    'find_and_save.py': '43eaee81ac36ce37e263957b5a4a60379a1c3632a433ff9d9f21b48b4f09682e',
    'only_grab.py': '785d4cf9b327cf6e28bc980639477f8d59b7aacd8b56122060e23612b71240a1',
    'proxy_server.py': '0b00670288d57322d99962c68883590a670f1f50752db29c53f7cd455693ffb3',
}


def run_in_child(case, module):
    """Keep aiohttp's process-lifetime pycares worker out of Desktop shutdown checks."""
    test = f'{type(case).__name__}.{case._testMethodName}'
    child = subprocess.run([sys.executable, '-B', '-m', module, test], cwd=files.ROOT,
                           capture_output=True, text=True, timeout=30)
    case.assertEqual(child.returncode, 0, child.stderr)
    case.assertIn('Ran 1 test', child.stderr)
    case.assertNotIn('skipped=', child.stderr)


def example(name):
    source = (Path(EXAMPLES) / name).read_bytes()
    if hashlib.sha256(source).hexdigest() != DIGESTS[name]:
        raise ValueError('unexpected upstream example')
    return source


@unittest.skipUnless(EXAMPLES, 'set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to v0.3.2 examples')
class OriginalQueues(unittest.TestCase):
    setUp = files.Migration.setUp

    def test_three_unedited_release_consumers_and_readme_grab(self):
        us = dict(self.rows[0], country='US')
        self.file.write_text(json.dumps([us, dict(us, valid_until=self.now), dict(self.rows[7], country='GB'),
                                         self.rows[8], self.rows[9]]))
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker']
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(files.ROOT), os.environ.get('PYTHONPATH', '')]))

        def run(*args):
            result = subprocess.run([*cmd, *args], cwd=self.directory, env=env, text=True,
                                    capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn('PRIVATE', result.stdout + result.stderr)
            return result.stdout

        def launch(name):
            script = self.directory / name
            script.write_bytes(example(name))
            return run('run', '--file', self.file, '--confirm-owner', '--legacy-output', script)

        self.assertEqual(launch('basic.py').splitlines(),
                         ['Found proxy: <Proxy US 0.05s [HTTP] one.invalid:8080>',
                          'Found proxy: <Proxy GB 0.05s [HTTPS] two.invalid:8443>',
                          'Found proxy: <Proxy FR 0.05s [HTTP] four.invalid:8080>'])
        output = self.directory / 'proxies.txt'
        self.assertEqual(launch('find_and_save.py'), '')
        self.assertEqual(output.read_text(), 'http://one.invalid:8080\nhttps://two.invalid:8443\nhttp://four.invalid:8080\n')
        self.assertEqual(launch('only_grab.py'), '')
        self.assertEqual(output.read_text(), 'one.invalid:8080\ntwo.invalid:8443\n')
        output.rename(self.directory / 'addresses.txt')
        self.assertEqual(run('-t', '8', 'grab', '--countries', 'US', '--limit', '10', '--outfile', './proxies.txt',
                             '--file', self.file, '--legacy-output'), '')
        self.assertEqual(output.read_text(), '<Proxy US 0.05s [HTTP] one.invalid:8080>\n')


@unittest.skipUnless(EXAMPLES, 'set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to v0.3.2 examples')
class LocalServer(unittest.TestCase):
    add = personal.ListenerLimits.add
    check = personal.ListenerLimits.check

    def test_original_server_options_refused_then_local_aiohttp_client(self):
        if __name__ != '__main__':
            return run_in_child(self, 'tests.integrations.proxybroker.test_livebroker215')
        personal.ListenerLimits.setUp(self)
        self.desk.handle('connect', dict(ids=[self.access], confirm=True, backlog=100, prefer_connect=True))
        port = self.desk.listener.port
        app = SimpleNamespace(personal=self.desk)
        script = self.home / 'proxy_server.py'
        original = example(script.name).decode('utf-8')
        args = ['run', '--port', str(port), '--confirm-owner', str(script)]

        def launch(source, error=None):
            script.write_text(source)
            with (asyncio.Runner() as loop, redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err):
                result = proxybroker.main(args, app=app)
                self.assertFalse(asyncio.all_tasks(loop.get_loop()))
            self.assertEqual(result, 2 if error else 0, err.getvalue())
            if error:
                self.assertEqual(json.loads(err.getvalue().splitlines()[-1]), dict(error=error))
            return out.getvalue()

        # Keep the actual fetch, concurrent consumer, serve call and stop. Use
        # only a fixture URL even if a future adapter accidentally admits all options.
        source = original.replace('8888  # by default', str(port))
        source = source[:source.index('    urls = [')] + (
            "    urls = ['http://service.invalid/owned']\n" + source[source.index('    proxy_url = '):])
        self.assertEqual(launch(source, 'unsupported_mode'), '')
        self.resolve.assert_not_awaited()
        source = source.replace("[('HTTP', 'High'), 'HTTPS', 'CONNECT:80']", "['HTTP', 'HTTPS']")
        source = source.replace('max_tries=3,', 'max_tries=1,')
        source = ''.join(line for line in source.splitlines(keepends=True)
                         if not line.strip().startswith(('min_req_proxy=', 'max_error_rate=', 'http_allowed_codes=')))

        def peer():
            with self.upstream.accept()[0] as sock, sock.makefile('rb') as reader:
                sock.settimeout(4)
                for request in (b'CONNECT service.invalid:80 HTTP/1.1\r\n', b'GET /owned HTTP/1.1\r\n'):
                    self.assertEqual(reader.readline(), request)
                    while (header := reader.readline()) != b'\r\n':
                        self.assertTrue(header)
                    if request.startswith(b'CONNECT'):
                        sock.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
                sock.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 11\r\n'
                             b'Connection: close\r\n\r\n{"ok":true}')

        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(peer)
            output = launch(source)
            result.result(timeout=5)
        self.assertIn("Content: {'ok': True}", output)
        self.resolve.assert_awaited_once()
        self.assertTrue(self.desk.listener.server.is_serving())
        self.desk.handle('disconnect', {})


if __name__ == '__main__':
    unittest.main()
