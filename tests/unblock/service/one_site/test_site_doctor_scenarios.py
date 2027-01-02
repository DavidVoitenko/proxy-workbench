"""Fake-server scenarios and `proxy-workbench unblock` CLI tests for site doctor (4.8.0)."""
from __future__ import annotations

import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import tempfile
import unittest
from unittest import mock

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n
from proxy_workbench.unblock.diagnosis.diagnose_net import HTTP, Visit
from proxy_workbench.unblock.service import sites
from proxy_workbench.unblock.service.one_site import fit, fit_more
from proxy_workbench.unblock.terminal import shared as terminal_shared
from tests.support.offline_guard import offline_network
from tests.unblock.service import test_unblock_auto as ladder
from tests.unblock.service.test_unblock_service import link, until


OPEN = Visit('ok', 'ok', HTTP(200, 1024))
REFUSED_403 = Visit('ok', 'ok', HTTP(403, 512))
CAPTCHA = Visit('ok', 'ok', HTTP(200, 512, captcha=True))
SILENT = Visit('timeout')


class SiteDoctorScenarios(ladder.Case):
    def _set_sample(self, replies):
        class FakeSample:
            def __init__(self, port, login=None):
                self.total = 0

            async def visit(self, host, port, name, *, timeout, ask=None):
                self.total += 1200
                ans, delay = replies.get(host, (OPEN, 0.0))
                if delay:
                    await asyncio.sleep(delay)
                return ans

        return mock.patch.object(fit, '_Sample', FakeSample)

    def test_403_refusal_blames_site(self):
        self.ok('add', text=link('One', 443))
        self.opens.add('One')
        self.start()
        with self._set_sample({'shop.example': (REFUSED_403, 0.0), 'www.gstatic.com': (OPEN, 0.0)}):
            res = self.job('sites.slow', site='shop.example')
        self.assertEqual(res['state'], 'done')
        self.assertEqual(res['result']['code'], 'site')
        self.assertEqual(res['result']['status'], 403)
        self.assertGreater(res['result']['bytes'], 0)
        self.assertLess(res['result']['bytes'], 2_000_000)

    def test_slow_site_vs_fast_reference_blames_site(self):
        self.ok('add', text=link('One', 443))
        self.opens.add('One')
        self.start()
        with self._set_sample({'slow.example': (OPEN, 0.9), 'www.gstatic.com': (OPEN, 0.02)}):
            res = self.job('sites.slow', site='slow.example')
        self.assertEqual(res['state'], 'done')
        self.assertEqual(res['result']['code'], 'site')
        self.assertGreaterEqual(res['result']['site_ms'], 750)
        self.assertLess(res['result']['reference_ms'], 500)

    def test_silent_server_with_fast_peer_blames_server(self):
        self.ok('add', text=link('One', 443))
        self.ok('add', text=link('Two', 444))
        self.opens.update({'One', 'Two'})
        self.start()
        two_id = self.ident('Two')
        with mock.patch.object(fit, '_peers', return_value=[90]):
            with self._set_sample({'shop.example': (SILENT, 0.0), 'www.gstatic.com': (SILENT, 0.0)}):
                res = self.job('sites.slow', site='shop.example')
        self.assertEqual(res['state'], 'done')
        self.assertEqual(res['result']['code'], 'server')
        self.assertEqual(res['result']['peers'], 1)
        self.assertEqual(res['result']['other_ms'], 90)
        self.assertTrue(two_id)

    def test_silent_server_with_two_slow_peers_blames_network(self):
        self.ok('add', text=link('One', 443))
        self.opens.add('One')
        self.start()
        with mock.patch.object(fit, '_peers', return_value=[920, 1100]):
            with self._set_sample({'shop.example': (SILENT, 0.0), 'www.gstatic.com': (SILENT, 0.0)}):
                res = self.job('sites.slow', site='shop.example')
        self.assertEqual(res['state'], 'done')
        self.assertEqual(res['result']['code'], 'network')
        self.assertEqual(res['result']['peers'], 2)

    def test_one_server_opens_site_another_does_not_keeps_connection_and_switches(self):
        self.ok('add', text=link('Bad', 443))
        self.ok('add', text=link('Good', 444))
        self.opens.update({'Bad', 'Good'})
        self.start()
        bad_id, good_id = self.ident('Bad'), self.ident('Good')
        self.ok('select', id=bad_id)
        until(lambda: (self.view()['current'] or {}).get('id') == bad_id)
        # Switch back to auto strategy so retry is allowed to switch.
        self.ok('select', id='auto')
        self.ok('save_options', strategy='auto')
        session = self.sessions[-1]
        self.assertEqual(session.state()['state'], 'on')
        current_before = session.state()['current']['id']
        other_id = good_id if current_before == bad_id else bad_id

        async def fake_ask(network, names, seconds):
            return {name: 'site_refused' for name in names}

        def fake_beside(sess, nodes, names, stopped):
            return [(n, {name: (None if n.key[:16] == other_id else 'site_refused') for name in names}) for n in nodes]

        with mock.patch.object(fit, '_ask', fake_ask), mock.patch.object(fit, '_beside', fake_beside):
            res = self.job('sites.retry', site='example.org')
        self.assertEqual(res['state'], 'done')
        self.assertTrue(res['result']['changed'])
        self.assertEqual(res['result']['before'], 'site_refused')
        self.assertEqual(res['result']['previous'], current_before)
        self.assertEqual(res['result']['current'], other_id)
        self.assertEqual(session.state()['state'], 'on')

    def test_gone_pinned_server_waits_and_accepts_user_answers(self):
        self.ok('add', text=link('One', 443))
        self.ok('add', text=link('Two', 444))
        self.opens.update({'One', 'Two'})
        self.start()
        one_id, two_id = self.ident('One'), self.ident('Two')
        pinned = self.ok('site.pin', site='chatgpt', id=one_id)
        self.assertEqual(pinned['items'][0]['site'], 'chatgpt.com')
        self.assertEqual(pinned['items'][0]['server'], one_id)

        # Simulate pinned server going down in health.
        session = self.sessions[-1]
        with mock.patch.object(self.service.connection, 'health', return_value={one_id: {'code': 'site_unreachable'}}):
            self.service.loop.run(self.service.pins.tick(), 10)
            waiting = self.ok('site.pins')['waiting']
            self.assertEqual(len(waiting), 1)
            self.assertEqual(waiting[0]['site'], 'chatgpt.com')
            self.assertEqual(waiting[0]['server'], one_id)
            self.assertEqual(waiting[0]['choices'], ['wait', 'switch', 'unpin'])
            # Wait keeps the site waiting on REJECT (never switched silently).
            waited = self.ok('site.pin.answer', site='chatgpt.com', choice='wait')
            self.assertTrue(waited['waiting'][0]['waiting'])
            self.assertEqual(self.service.pins.saved()['chatgpt.com'], one_id)
            # Switch moves pin to healthy server Two.
            switched = self.ok('site.pin.answer', site='chatgpt.com', choice='switch', id=two_id)
            self.assertEqual(switched['items'][0]['server'], two_id)
            self.assertEqual(switched['waiting'], [])
        # Protections always win over pins.
        self.assertEqual(self.service.pins.paused_reason({'shield': 'two'}), 'shield_on')
        self.assertEqual(self.service.pins.paused_reason({'chain': ['a', 'b']}), 'shield_on')
        self.assertEqual(self.service.pins.paused_reason({'only': 'tor'}), 'shield_on')
        self.assertEqual(self.service.pins.paused_reason({'only': 'sealed'}), 'shield_on')
        self.assertEqual(self.service.pins.paused_reason({'strategy': 'manual'}), 'manual')
        # Unpin removes the pin.
        self.assertEqual(self.ok('site.unpin', site='chatgpt.com')['items'], [])
        self.assertEqual(session.options.site_pins, {})

    def test_cli_pin_unpin_all_actually_clears_service_pins(self):
        self.ok('add', text=link('One', 443))
        self.opens.add('One')
        self.start()
        one_id = self.ident('One')
        self.ok('site.pin', site='chatgpt', id=one_id)
        self.ok('site.pin', site='claude', id=one_id)
        self.assertEqual(len(self.ok('site.pins')['items']), 2)

        class RealAdapter:
            def __init__(self, svc):
                self._svc = svc

            def act(self, action, **kw):
                reply = self._svc.act({'action': action, **{k: v for k, v in kw.items() if v is not None}})
                if not reply['ok']:
                    raise AssertionError(reply)
                return reply

            def show(self, body, *lines):
                pass

        import argparse
        args = argparse.Namespace(command='pin', target=None, unpin=True, all=True, answer=None, server=None)
        self.assertEqual(fit_more.cli_run(args, RealAdapter(self.service)), 0)
        self.assertEqual(self.ok('site.pins')['items'], [])


class UnblockCliSiteDoctorTests(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(terminal_shared, 'POLL', 0.01)
        patch.start()
        self.addCleanup(patch.stop)

    def _fake_client_cls(self):
        recorded = self.recorded

        class FakeClient:
            def __init__(self, args, *, control=False):
                self.json = bool(getattr(args, 'json', False))

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def act(self, action, **kw):
                recorded.append(('act', action, kw))
                if action in ('site.pins', 'site.pin', 'site.unpin', 'site.pin.answer'):
                    return dict(
                        ok=True, enabled=True, paused='shield_on',
                        items=[dict(site='chatgpt.com', server='1111111111111111', name='Server A', state='waiting', reason='node_unavailable')],
                        waiting=[dict(site='chatgpt.com', server='1111111111111111', name='Server A', reason='node_unavailable', choices=['wait', 'switch', 'unpin'])],
                    )
                return dict(ok=True)

            def job(self, action, **kw):
                recorded.append(('job', action, kw))
                if action == 'sites.retry':
                    return dict(site=kw['site'], previous='aaa', before='site_refused', current='bbb', changed=True, code=None)
                if action == 'sites.slow':
                    return dict(code='server', site_ms=910, reference_ms=880, status=0, other_ms=90, peers=1, bytes=2400)
                if action == 'media.check':
                    return dict(through=True, country='NL', checks=[
                        dict(site='www.capcut.com', ok=True, code=None, part='/templates', service='capcut'),
                    ])
                if action == 'calls.check':
                    return dict(ok=True, changed=False, suggested=None, apps=[
                        dict(app='telegram', name='Telegram', ok=True, udp_ms=34, code=None),
                    ])
                raise AssertionError(action)

            def show(self, body, *lines):
                if self.json:
                    print(json.dumps({'ok': True, **body}, ensure_ascii=False))
                else:
                    for line in lines:
                        print(line)

        return FakeClient

    def _run(self, *argv, lang='en'):
        self.recorded = []
        out, err = io.StringIO(), io.StringIO()
        cls = self._fake_client_cls()
        with mock.patch.object(i18n, 'LANG', lang), \
                mock.patch.object(terminal_shared, 'Client', cls), \
                mock.patch('proxy_workbench.unblock.terminal.commands.Client', cls):
            with redirect_stdout(out), redirect_stderr(err):
                code = entry.main(['unblock', *argv])
        return code, out.getvalue(), err.getvalue()

    def test_retry_slow_media_pin_calls_text_and_json_en_ru(self):
        code, out, _ = self._run('retry', 'example.org', lang='en')
        self.assertEqual(code, 0)
        self.assertIn('example.org', out)
        self.assertIn('Another server is connected now', out)

        code, out, _ = self._run('retry', 'example.org', '--json')
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)['changed'])

        code, out, _ = self._run('slow', 'example.org', lang='ru')
        self.assertEqual(code, 0)
        self.assertIn('Причина в сервере', out)
        self.assertIn('server site_ms=910', out)

        code, out, _ = self._run('slow', 'example.org', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['code'], 'server')

        code, out, _ = self._run('media', 'capcut', lang='en')
        self.assertEqual(code, 0)
        self.assertIn('www.capcut.com/templates: opens', out)

        code, out, _ = self._run('pin', 'list', lang='ru')
        self.assertEqual(code, 0)
        self.assertEqual(self.recorded, [('act', 'site.pins', {})])
        self.assertIn('chatgpt.com -> Server A', out)
        self.assertIn('Ждёт решения', out)
        self.assertNotIn('shield_on', out)
        self.assertNotIn('node_unavailable', out)

        code, out, _ = self._run('pin', 'chatgpt', lang='en')
        self.assertEqual(code, 0)
        self.assertEqual(self.recorded, [('act', 'site.pin', {'site': 'chatgpt', 'id': None})])

        code, out, _ = self._run('pin', 'chatgpt', '--server', '1111111111111111', lang='en')
        self.assertEqual(code, 0)
        self.assertEqual(self.recorded, [('act', 'site.pin', {'site': 'chatgpt', 'id': '1111111111111111'})])

        code, out, _ = self._run('pin', 'chatgpt', '--unpin', lang='en')
        self.assertEqual(code, 0)
        self.assertEqual(self.recorded, [('act', 'site.unpin', {'site': 'chatgpt'})])

        code, out, _ = self._run('pin', 'chatgpt', '--answer', 'wait', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(self.recorded, [('act', 'site.pin.answer', {'site': 'chatgpt', 'choice': 'wait', 'id': None})])
        self.assertTrue(json.loads(out)['enabled'])

        code, out, _ = self._run('pin', '--unpin', '--all', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(self.recorded, [('act', 'site.unpin', {'all': True})])
        self.assertTrue(json.loads(out)['ok'])

        for bad in (
            ('pin', '--unpin'),
            ('pin', '--answer', 'wait'),
            ('pin', '--server', '1111111111111111'),
            ('pin', 'list', '--unpin'),
            ('pin', 'list', '--answer', 'wait'),
            ('pin', 'chatgpt', '--unpin', '--all'),
            ('pin', 'chatgpt', '--unpin', '--answer', 'wait'),
            ('pin', '--all'),
        ):
            with self.subTest(bad=bad):
                code, out, _ = self._run(*bad, '--json')
                self.assertEqual(code, 1)
                self.assertEqual(self.recorded, [])
                self.assertEqual(json.loads(out)['code'], 'invalid_request')

        code, out, _ = self._run('calls', 'telegram', lang='en')
        self.assertEqual(code, 0)
        self.assertIn('Telegram: ok (34 ms)', out)

    def test_retry_never_calls_a_site_that_opens_a_failure(self):
        self.recorded = []
        for before, changed, code, words in ((None, False, 0, 'opens.\nThe server is unchanged.'), (None, True, 0, 'Another server is connected'),
                                             ('site_refused', False, 1, 'No suitable replacement')):
            found = dict(site='example.org', previous='aaa', before=before, current='bbb', changed=changed, code=None)
            with self.subTest(before=before, changed=changed):
                cls = self._fake_client_cls()
                cls.job = lambda client, action, **fields: found
                out = io.StringIO()
                with mock.patch.object(i18n, 'LANG', 'en'), mock.patch('proxy_workbench.unblock.terminal.commands.Client', cls), redirect_stdout(out):
                    self.assertEqual(entry.main(['unblock', 'retry', 'example.org']), code)
                self.assertIn(words, out.getvalue())


class RealClientTests(unittest.TestCase):
    """The command of a person, with the real client and the real service of an empty folder. Nothing is connected."""

    def run_it(self, *argv):
        guard = self.enterContext(offline_network())
        folder = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = entry.main(['unblock', *argv, '--json', '--data', folder])
        self.assertEqual(guard, [])
        return code, json.loads(out.getvalue().splitlines()[-1])

    def test_the_pins_of_an_empty_folder(self):
        code, reply = self.run_it('pin', 'list')
        self.assertEqual((code, reply['ok'], reply['items'], reply['enabled']), (0, True, [], False))

    def test_without_a_connection_each_command_says_so(self):
        for argv in (('slow', 'example.org'), ('retry', 'example.org'), ('calls', 'telegram'), ('pin', 'example.org')):
            with self.subTest(argv=argv):
                code, reply = self.run_it(*argv)
                self.assertEqual((code, reply['ok'], reply['code']), (1, False, 'not_running'))


if __name__ == '__main__':
    unittest.main()
