"""Use the public CLI and a synthetic local Fresh export only."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / 'examples' / 'proxybroker' / 'queue_app.py'


class Migration(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.directory / 'PRIVATE-fresh.json'
        self.now = int(time.time())
        row = dict(proxy='http://one.invalid:8080', country='DE', checked_at=self.now - 20,
                   valid_until=self.now + 300, latency_ms=50, min_target_reliability=1)
        self.rows = [
            row, row.copy(),
            dict(row, proxy='http://old.invalid:8080', checked_at=self.now - 900),
            dict(row, proxy='http://expired.invalid:8080', valid_until=self.now),
            dict(row, proxy='http://future.invalid:8080', checked_at=self.now + 60),
            dict(row, proxy='http://unknown.invalid:8080', min_target_reliability=None),
            dict(row, proxy='http://failed.invalid:8080', min_target_reliability=0),
            dict(row, proxy='https://two.invalid:8443', country='NL'),
            dict(row, proxy='socks5://three.invalid:1080', country='DE'),
            dict(row, proxy='http://four.invalid:8080', country='FR'),
        ]
        self.file.write_text(exportsvc.render_current_results(self.rows, 'json'), encoding='utf-8')

    def launch(self, *args, error=None):
        command = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', 'run', *args]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=15, text=True)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if error:
            self.assertEqual(json.loads(result.stderr), {'error': error})
            self.assertEqual(result.stdout, '')
        else:
            self.assertEqual(result.stderr, '')
        self.assertNotIn('PRIVATE', result.stdout + result.stderr)
        return result.stdout

    def test_existing_import_and_queue_app_through_cli(self):
        out = self.launch('--file', self.file, '--confirm-owner', APP)
        self.assertEqual(out.splitlines(), ['one.invalid 8080 DE', 'two.invalid 8443 NL'])
        direct = subprocess.run([sys.executable, '-B', APP], cwd=ROOT, capture_output=True, timeout=15, text=True)
        self.assertNotEqual(direct.returncode, 0)
        self.assertIn('proxybroker run', direct.stderr)

    def test_grab_with_sibling_import_and_script_arguments(self):
        script = self.directory / 'grab.py'
        (self.directory / 'helper.py').write_text('from proxybroker import Broker, Proxy\n', encoding='utf-8')
        script.write_text("""import asyncio, sys
from helper import Broker, Proxy
async def main():
    q = asyncio.Queue()
    b = Broker(queue=q, loop=asyncio.get_running_loop())
    await b.grab(countries=[sys.argv[1]], limit=1)
    item = await q.get()
    assert isinstance(item, Proxy)
    print(item.host, item.types, item.avg_resp_time, sys.argv[2])
    assert await q.get() is None
if __name__ == '__main__':
    asyncio.run(main())
""", encoding='utf-8')
        out = self.launch('--file', self.file, '--confirm-owner', script, 'fr', '--help')
        self.assertEqual(out, "four.invalid {'HTTP': None} 0.05 --help\n")

    def test_fail_before_script_for_unapproved_input(self):
        script = self.directory / 'never.py'
        script.write_text('raise AssertionError("script started")', encoding='utf-8')
        self.launch('--file', self.file, script, error='invalid_arguments')
        self.launch('--confirm-owner', script, error='invalid_arguments')
        self.launch('--confirm-owner', '--file', 'https://PRIVATE.invalid/data', script, error='invalid_file')
        self.launch('--confirm-owner', '--file', self.file, 'https://PRIVATE.invalid/app.py', error='invalid_script')
        self.file.write_text(json.dumps(self.rows + [dict(self.rows[0], proxy='http://user:PRIVATE@x.invalid:80')]))
        self.launch('--confirm-owner', '--file', self.file, script, error='invalid_results')

    def scope(self):
        return proxybroker.local_proxybroker(file=self.file, confirm_owner=True)

    def test_scoped_import_never_replaces_an_existing_module(self):
        with self.assertRaisesRegex(proxybroker.BrokerError, '^owner_confirmation_required$'):
            with proxybroker.local_proxybroker(file=self.file, confirm_owner=1):
                self.fail()
        previous = object()
        with patch.dict(sys.modules, {'proxybroker': previous}):
            with self.assertRaisesRegex(proxybroker.BrokerError, '^module_in_use$'):
                with self.scope():
                    self.fail()
            self.assertIs(sys.modules['proxybroker'], previous)
        with self.assertRaisesRegex(RuntimeError, 'script exit'):
            with self.scope() as module:
                from proxybroker import Broker
                self.assertIs(Broker, module.Broker)
                raise RuntimeError('script exit')
        self.assertNotIn('proxybroker', sys.modules)
        with self.scope(), self.assertRaisesRegex(proxybroker.BrokerError, '^scope_closed$'):
            asyncio.run(Broker(asyncio.Queue()).find())

    def test_pin_admission_and_recheck_expiry(self):
        async def run():
            with patch.object(proxybroker, 'time') as clock:
                clock.time.return_value = self.now
                with self.scope() as module:
                    q = asyncio.Queue()
                    b = module.Broker(q)
                    self.file.write_text(json.dumps([dict(self.rows[0], proxy='http://foreign.invalid:80')]))
                    clock.time.return_value += 100
                    await b.find(['HTTP'], countries=['DE'], post=False, strict=False, data=None, dnsbl=None)
                    self.assertEqual(q.get_nowait().host, 'one.invalid')
                    self.assertIsNone(q.get_nowait())
                    clock.time.return_value += 200
                    await b.grab()
                    self.assertIsNone(q.get_nowait())
                    self.assertTrue(q.empty())
        asyncio.run(run())

    def test_unsupported_modes_never_widen_the_selection(self):
        async def run():
            with self.scope() as module:
                q = asyncio.Queue()
                for kwargs in (dict(providers=['PRIVATE']), dict(file=self.file), dict(app=object())):
                    with self.assertRaisesRegex(module.BrokerError, '^unsupported_mode$'):
                        module.Broker(q, **kwargs)
                b = module.Broker(q)
                for kwargs in (dict(post=True), dict(strict=True), dict(data=['PRIVATE']), dict(dnsbl=['PRIVATE']),
                               dict(types=[('HTTP', 'High')]), dict(countries=['GB', 'PRIVATE']), dict(limit=True)):
                    with self.assertRaisesRegex(module.BrokerError, '^(unsupported_mode|invalid_filter|invalid_limit)$'):
                        await b.find(**kwargs)
                    self.assertIsNone(q.get_nowait())
                    self.assertTrue(q.empty())
                with self.assertRaisesRegex(module.BrokerError, '^unsupported_mode$'):
                    await b.serve(port=8080)
        asyncio.run(run())

    def test_stop_with_full_queue_then_reuse_and_cancel(self):
        async def run():
            with self.scope() as module:
                q = asyncio.Queue(maxsize=1)
                broker = module.Broker(q)
                for cancel in (False, True):
                    task = asyncio.create_task(broker.grab())
                    while not q.full():
                        await asyncio.sleep(0)
                    await asyncio.sleep(0)
                    if cancel:
                        task.cancel()
                        with self.assertRaises(asyncio.CancelledError):
                            await task
                    else:
                        broker.stop()
                        await task
                    self.assertIsNone(q.get_nowait())
                    q.task_done()
                    await q.join()
                    self.assertTrue(q.empty())
        asyncio.run(asyncio.wait_for(run(), 3))
