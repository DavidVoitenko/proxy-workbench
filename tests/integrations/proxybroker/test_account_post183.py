"""A separate one-account POST confirmation never grants another request."""
import asyncio
import io
import json
import sys
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import post as personal_post
from proxy_workbench.integrations.proxybroker import queue as proxybroker, serve as proxybroker_serve
from tests.integrations.proxybroker import test_broker_preflight166 as preflight
from tests.proxies.own import test_broker_serve168 as vault
from tests.proxies.own import test_personal_tls179 as tls
from tests.proxies.own.test_ca_integration import Target

_URL = 'https://site.test/owner-post'


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class ControlledPost(unittest.TestCase):
    start = tls.VerifiedPersonalTLS.start
    options = tls.VerifiedPersonalTLS.options
    check = tls.VerifiedPersonalTLS.check

    def setUp(self):
        tls.VerifiedPersonalTLS.setUp(self)
        self.check(_URL)
        self.desk.close()
        self.requests = []
        self.reply = 200

        def respond(handler):
            self.requests.append((handler.path, handler.headers['Content-Length'],
                                  handler.headers.get('Proxy-Authorization'), handler.headers.get('Cookie')))
            handler.send_response(self.reply)
            if self.reply == 302:
                handler.send_header('Location', 'https://wrong.test/redirect')
            if self.reply == 429:
                handler.send_header('Retry-After', '60')
            handler.send_header('Content-Length', '2')
            handler.end_headers()
            handler.wfile.write(b'ok')

        self.enterContext(patch.object(Target, 'do_POST', respond, create=True))
        self.base = ['post-check', *self.options(), '--target', _URL]
        self.listen = ['--verify-ssl', 'serve', *self.options(), '--post', '--types', 'HTTP', '--seconds', '1', '--json']

    def cli(self, *args, status=0, error=None):
        with patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(['proxybroker', *args])
        output = out.getvalue() + err.getvalue()
        self.assertEqual(code, 2 if error else status, output)
        for marker in (str(self.data), self.access, vault.PASSWORD, 'local-test-secret', 'site.test', 'owner-post'):
            self.assertNotIn(marker, output)
        if error:
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            self.assertFalse(out.getvalue())
            return
        self.assertFalse(err.getvalue())
        return json.loads(out.getvalue())

    def approved(self):
        preview = self.cli(*self.base)
        self.assertEqual(preview['state'], 'preview')
        self.assertFalse(preview['attempted_now'])
        self.assertFalse(self.requests)
        return [*self.base, '--confirm-post', preview['confirm_post']]

    def test_explicit_post_check_then_offline_preflight_and_cli(self):
        cmd = self.approved()
        self.cli(*self.listen, error='account_filter_mismatch')
        result = self.cli(*cmd)
        self.assertTrue(result['attempted_now'])
        self.assertEqual(result['state'], 'passed')
        self.assertEqual(self.requests, [('/owner-post', '0', None, None)])
        self.assertEqual(self.cli(*cmd), dict(result, attempted_now=False))
        self.assertEqual(self.cli(*self.base), dict(result, attempted_now=False))
        report = preflight.invoke(self, *self.options(), '--', '--verify-ssl', 'serve', '--post', '--types', 'HTTP',
                                  stdin=vault.PASSWORD + '\n')
        self.assertEqual(report['result'], 'matched')
        digest = report['preflight_sha256']
        result = self.cli(*self.listen, '--confirm-preflight', digest)
        self.assertTrue(result['address'].startswith('http://127.0.0.1:'))
        self.cli(*(w for w in self.listen if w != '--post'), '--confirm-preflight', digest, error='preflight_mismatch')
        self.assertEqual(len(self.requests), 1)

    def test_account_target_expiry_and_duplicate_arguments(self):
        plan = self.approved()
        self.cli(*plan, '--target', _URL, error='invalid_arguments')
        self.cli(*plan, '--confirm-post', plan[-1], error='invalid_arguments')
        self.cli(*plan[:-1], '2' * 64, error='post_check_changed')
        self.cli(*self.listen, '--post', error='invalid_arguments')
        for url in ('http://site.test/owner-post', _URL + '/different', _URL + '?version=1',
                    'https://other.invalid/owner-post', 'https://site.test:444/owner-post'):
            changed = list(plan)
            changed[changed.index(_URL)] = url
            self.cli(*changed, error='post_target_mismatch')
        with patch.object(time, 'time', return_value=time.time() + 301):
            self.cli(*plan, error='verified_get_required')
        self.assertFalse(self.requests)

    def test_redirect_is_a_terminal_failure_for_this_get(self):
        self.reply = 302
        cmd = self.approved()
        result = self.cli(*cmd, status=1)
        self.assertEqual(result['state'], 'failed')
        self.assertEqual(self.cli(*cmd, status=1), dict(result, attempted_now=False))
        self.cli(*self.listen, error='account_filter_mismatch')
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(len(self.service.requests), 2)

    def test_retry_after_stays_in_the_vault(self):
        self.reply = 429
        cmd = self.approved()
        result = self.cli(*cmd, status=1)
        self.assertEqual(result['state'], 'service_pause')
        self.assertEqual(self.cli(*cmd, status=1), dict(result, attempted_now=False))
        self.cli(*self.listen, error='account_filter_mismatch')
        self.assertEqual(len(self.requests), 1)
        with patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')), \
                proxybroker_serve._file_desk(self.data, True) as desk:
            self.assertGreater(desk._db['file'].execute('SELECT retry_at FROM private_check_delay').fetchone()[0],
                               time.time())

    def test_lost_reply_keeps_one_durable_reservation(self):
        cmd = self.approved()

        def no_result(command):
            asyncio.run(command)
            raise OSError('PRIVATE')

        with patch.object(personal_post, '_run', side_effect=no_result):
            self.cli(*cmd, error='gateway_unavailable')
        saved = self.cli(*cmd, status=1)
        self.assertEqual(saved['state'], 'unconfirmed')
        self.assertFalse(saved['attempted_now'])
        self.cli(*self.listen, error='account_filter_mismatch')
        self.assertEqual(len(self.requests), 1)

    def test_live_python_port_revalidates_current_get_and_keeps_caller_limits(self):
        cmd = self.approved()
        result = self.cli(*cmd)
        self.assertEqual(result['state'], 'passed')
        with patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')), \
                proxybroker_serve._file_desk(self.data, True) as desk:
            desk.handle('connect', {'ids': [self.access], 'confirm': True})
            port = desk.listener.port
            app = SimpleNamespace(personal=desk)

            async def accept(producer, allow):
                task = asyncio.create_task(producer.serve(port=port, post=True, types=['HTTP'], seconds=10))
                lease = await asyncio.wait_for(producer.queue.get(), 4)
                producer.queue.task_done()
                if allow:
                    self.assertEqual(lease.port, port)
                    producer.stop()
                    self.assertEqual(await task, 'stopped')
                else:
                    self.assertIsNone(lease)
                    with self.assertRaisesRegex(proxybroker.BrokerError, 'account_filter_mismatch'):
                        await task

            async def exercise():
                await accept(proxybroker.Broker(asyncio.Queue(), app=app), True)
                with proxybroker.local_proxybroker(app=app, port=port, confirm_owner=True) as adapter:
                    await accept(adapter.Broker(asyncio.Queue()), True)
                    with desk.lock:
                        desk._db['file'].execute("UPDATE private_service_post SET binding='different'")
                    await accept(adapter.Broker(asyncio.Queue()), False)

            asyncio.run(exercise())
            desk.handle('disconnect', {})
        self.assertEqual(len(self.requests), 1)

    def test_another_login_on_the_same_endpoint_cannot_use_the_record(self):
        self.cli(*self.approved())
        with (patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')),
              proxybroker_serve._file_desk(self.data, True) as desk):
            url = f'http://other:other-local-test-secret@proxy.test:{self.service.server_port}'
            ticket = desk.handle('preview', {'text': url})['ticket']
            rows = desk.handle('import', {'ticket': ticket, 'storage': 'file', 'provider': 'Local'})['items']
            other, = [item['id'] for item in rows if item['id'] != self.access]
            desk.handle('check', {'target': _URL, 'ids': [other]})
            desk.worker.join(5)
            self.assertFalse(desk.running)
        other_port = [other if w == self.access else w for w in self.listen]
        self.cli(*other_port, error='account_filter_mismatch')
        self.assertEqual(len(self.requests), 1)

    def test_policy_change_while_resolving_does_not_send_a_post(self):
        cmd = self.approved()

        async def change(*args, **kwargs):
            (self.data / 'denylist.txt').write_text('proxy.test\n', encoding='utf-8')
            return '127.0.0.1'

        with patch.object(personal_post.personal_check, 'resolve_address', side_effect=change):
            self.cli(*cmd, status=1)
        self.assertFalse(self.requests)

    def test_changed_check_does_not_inherit_the_post(self):
        cmd = self.approved()
        self.cli(*cmd)
        with patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')), \
                proxybroker_serve._file_desk(self.data, True) as desk:
            desk.handle('check', {'target': _URL, 'ids': [self.access]})
            desk.worker.join(5)
            self.assertFalse(desk.running)
        self.cli(*cmd, error='post_check_changed')
        self.cli(*self.listen, error='account_filter_mismatch')
        self.assertEqual(self.cli(*self.base)['state'], 'preview')
        self.assertEqual(len(self.requests), 1)
