"""Commands for own hardware, servers and programs: a preview, a question, and secrets that stay private."""
from __future__ import annotations

import asyncio
from functools import partial
import json
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.gateway.rotation import mobile as rotation_mobile, modem as rotation_modem
from proxy_workbench.unblock.servers import cloud_ip, cloud_providers
from proxy_workbench.unblock.service import service, jobs as service_jobs
from tests.gateway.rotation import test_rotation_modem as modems
from tests.unblock import test_unblock_cli as terminal
from tests.unblock.servers import test_unblock_cloud_ip as clouds
from tests.unblock.service import test_unblock_service as base


SECRET = 'SECRET-0123456789'
VLESS = ('vless://11111111-2222-3333-4444-555555555555@cdn.example.org:443'
         '?security=tls&type=ws&host=cdn.example.org&path=%2Fx#Mine')


class Case(terminal.Case):
    def answered(self, replies):
        """Record the requests and answer them. A job is done at once."""
        calls, last = [], {}

        def act(found, payload):
            if payload['action'] == 'state':
                return dict(ok=True, tools={}, jobs=[dict(id='1', state='done', done=0, total=None, **last)])
            fields = {key: value for key, value in payload.items() if key not in ('action', 'async')}
            calls.append((payload['action'], fields))
            reply = replies.get(payload['action'], {})
            last['result'] = dict(reply(fields) if callable(reply) else reply)
            return dict(ok=True, job='1') if payload.get('async') else dict(ok=True, **last['result'])
        patch = mock.patch.object(service.Service, 'act', act)
        patch.start()
        self.addCleanup(patch.stop)
        return calls


class AddressTests(Case):
    def test_the_link_is_private_and_the_change_is_asked_about(self):
        link = f'https://192.0.2.1/change?key={SECRET}'
        out, err = self.run_cli('address', 'save', stdin=link + '\n')
        self.assertNotIn(SECRET, out + err)
        self.run_cli('address', 'save', link, code=2)
        rotate = mock.AsyncMock(return_value=rotation_mobile.Result('changed', '198.51.100.1', '198.51.100.2'))
        with mock.patch.object(rotation_mobile.MobileRotator, 'rotate', rotate):
            self.assertEqual(self.json('address', 'change', code=1), dict(ok=False, code='confirm_required'))
            rotate.assert_not_called()
            self.assertIn('198.51.100.1 -> 198.51.100.2', self.run_cli('address', 'change', '--yes')[0])


class ModemTests(Case):
    def test_a_reconnection_is_shown_first(self):
        made = []

        def modem(kind, *, probe, allow_main, **options):
            made.append(modems.Scripted(allow_main=allow_main))
            self.assertEqual((kind, options), ('keenetic', dict(password=SECRET, interface='ISP')))
            self.assertTrue(probe.keywords['direct'])       # Past the connection that runs over this very modem.
            return made[-1]
        path = self.data / 'password'
        path.write_text(SECRET + '\n')
        fields = ('keenetic', '--interface', 'ISP', '--password-file', str(path))
        with mock.patch.object(rotation_modem, 'modem', modem):
            shown = self.json('modem', 'preview', *fields)
            self.assertEqual((shown['loses'], 'confirm' in shown), (['internet'], False))
            self.assertIn('the internet', self.run_cli('modem', 'change', *fields, code=1)[0])
            self.assertFalse(any('off' in item.log for item in made))
            result = self.json('modem', 'change', *fields, '--yes')
        self.assertEqual((result['state'], result['new']), ('changed', '198.51.100.2'))
        self.assertEqual([step for step in made[-1].log if step in ('off', 'on')], ['off', 'on'])


class CloudTests(Case):
    def setUp(self):
        super().setUp()
        self.loop, self.fake = service_jobs.Loop(), clouds.FakeVultr()
        self.loop.run(self.fake.start())
        self.addCleanup(self.loop.close)
        self.addCleanup(lambda: self.loop.run(self.fake.close()))

        def connect(provider, **options):
            self.assertEqual(provider, 'vultr')
            cloud = cloud_providers.Vultr(clouds.TOKEN, base=self.fake.base, timeout=5, poll=.002, patience=1.0)
            cloud.grace = .05
            return cloud
        writer = mock.Mock()
        for patch in (mock.patch.object(cloud_ip, 'connect', connect),
                      mock.patch.object(cloud_ip, 'rotate', partial(cloud_ip.rotate, settle=0)),
                      mock.patch.object(asyncio, 'open_connection', mock.AsyncMock(return_value=(None, writer)))):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_price_is_shown_and_the_keys_follow_the_address(self):
        self.run_cli('add', stdin=base.link('One').replace(base.link('One').split('@')[1].split(':')[0], clouds.OLD))
        fields = ('--provider', 'vultr', '--server', 'srv', '--address', clouds.OLD)
        out, _ = self.run_cli('cloud', 'preview', *fields)
        self.assertIn(clouds.OLD, out)
        self.assertIn('Will be deleted for good', out)
        self.run_cli('cloud', 'rotate', *fields, code=1)
        self.assertEqual(self.fake.exist(), {clouds.OLD})
        result = self.json('cloud', 'rotate', *fields, '--yes')
        self.assertEqual((result['ok'], result['active'], self.fake.on_server()), (True, clouds.NEW, {clouds.NEW}))
        rows = {row['server']: row['enabled'] for row in self.json('list')['nodes']}
        self.assertEqual(rows, {clouds.OLD: False, clouds.NEW: True})
        self.assertIn('no interrupted', self.run_cli('cloud', 'unfinished')[0])
        self.assertIn('nothing to finish', self.run_cli('cloud', 'recover', '--provider', 'vultr', '--yes')[0])

    def test_the_token_goes_to_the_keyring(self):
        kept = {}
        keychain = SimpleNamespace(set_password=lambda name, user, value: kept.update({user: value}),
                                   get_password=lambda name, user: kept.get(user),
                                   delete_password=lambda name, user: kept.pop(user))
        with mock.patch.object(cloud_ip, '_keychain', return_value=keychain):
            out, err = self.run_cli('cloud', 'token', '--provider', 'vultr', stdin=SECRET)
            self.assertNotIn(SECRET, out + err)
            self.assertIn(SECRET, kept['vultr'])
            self.run_cli('cloud', 'token', '--provider', 'vultr', '--forget')
        self.assertEqual(kept, {})


class ProgramTests(Case):
    def test_an_unknown_program_is_not_started_without_a_yes(self):
        def start(fields):
            return dict(started=True, id='a' * 16) if 'sha256' in fields else dict(started=False, sha256='f' * 64)
        calls = self.answered({'psiphon.start': start, 'tunnel.start': start})
        for name, fields in (('psiphon', ('--program', '/p', '--config', '/c')),
                             ('tunnel', ('run', 't.example.org', '--program', '/p', '--public-key', 'k', '--resolver', 'r'))):
            calls.clear()
            self.assertIn('f' * 64, self.run_cli(name, *fields, code=1)[0])
            self.assertEqual(len(calls), 1)
            self.assertIn('a' * 16, self.run_cli(name, *fields, '--yes')[0])
            self.assertEqual(calls[-1][1]['sha256'], 'f' * 64)

    def test_the_password_of_a_turn_server_comes_from_the_input(self):
        calls = self.answered({'turn.start': dict(id='a' * 16)})
        fields = ('turn', 'b' * 16, '--url', 'turns:turn.example.org', '--username', 'me')
        out, err = self.run_cli(*fields, stdin=SECRET + '\n')
        self.assertNotIn(SECRET, out + err)
        self.assertEqual(calls[0][1]['password'], SECRET)
        self.run_cli(*fields, '--shared-secret', stdin=SECRET)
        self.assertEqual(calls[-1][1]['secret'], SECRET)

    def test_strangers_are_helped_only_after_a_yes(self):
        calls = self.answered({'volunteer.preview': dict(confirm='token', warnings=[])})
        self.assertIn('Strangers', self.run_cli('volunteer', 'start', code=1)[0])
        self.assertEqual([name for name, _ in calls], ['volunteer.preview'])
        self.run_cli('volunteer', 'start', '--yes')
        self.assertEqual(calls[-1], ('volunteer.start', dict(confirm='token')))
        self.run_cli('volunteer', 'stop')
        self.assertEqual(calls[-1][0], 'volunteer.stop')

    def test_the_best_address_of_the_cdn_is_added(self):
        from proxy_workbench.unblock.ways import cdn
        self.run_cli('add', stdin=VLESS)
        ident = self.json('list')['nodes'][0]['id']
        edges = [cdn.Edge('104.16.0.1', 21.6, 0.0, True), cdn.Edge('104.16.0.2', None, 1.0, False, 'unreachable')]
        with mock.patch.object(cdn, 'scan', mock.AsyncMock(return_value=edges)):
            self.assertIn('104.16.0.1', self.run_cli('cdn', ident, '--count', '5')[0])
            self.json('cdn', ident, '--count', '5', '--add')
        self.assertIn('104.16.0.1', [row['server'] for row in self.json('list')['nodes']])


class WizardTests(Case):
    def test_the_task_and_the_switches_can_be_copied(self):
        screen = dict(code='waiting_for_phone', state='address_check', problem=None, todo=[], more=[
            dict(label='confirm', action='install', needs=[], values=dict(understood=True))],
            button=dict(label='answer', action='accept_phone_result', needs=['text'], values={}),
            data=dict(task=dict(link='pwb-entry://task/abc', text='{}', qr_svg=None), warnings=['clock_skew']))
        calls = self.answered({'entry.state': dict(entry=dict(step=screen)), 'entry.act': screen})
        out, _ = self.run_cli('relay', 'status')
        self.assertIn('pwb-entry://task/abc', out)
        self.assertIn('--set understood=true', out)
        self.assertIn('clock of the server', out)
        self.assertNotIn('answer:', out)
        for value in ('true', 'True', 'TRUE'):
            self.run_cli('relay', 'step', 'install', '--set', f'understood={value}')
            self.assertIs(calls[-1][1]['values']['understood'], True)
        self.assertEqual(self.json('relay', 'step', 'set_exit', '--set', f'link={base.link("One")}', code=1)['code'],
                         'key_in_argument')
        self.run_cli('relay', 'step', 'set_exit', stdin=base.link('One'))
        self.assertEqual(calls[-1][1]['values'], dict(link=base.link('One')))


class HandoffTests(Case):
    def test_a_file_is_made_and_opened(self):
        self.run_cli('add', stdin=terminal.ONE)
        made = self.json('handoff', 'create', self.json('list')['nodes'][0]['id'])
        self.assertEqual(self.json('handoff', 'open', made['path'], '--password-stdin', stdin='wrong', code=1)['code'],
                         'wrong_password')
        shown = self.json('handoff', 'open', made['path'], '--password-stdin', '--keep', stdin=made['password'] + '\n')
        self.assertEqual((shown['added'], shown['duplicates']), (0, 1))
        found = service.Service(self.data)
        codes = found.act(dict(action='handoff.codes', ids=[self.json('list')['nodes'][0]['id']], password=True))
        found.close()
        (self.data / 'password').write_text(codes['password'])
        self.run_cli('remove', self.json('list')['nodes'][0]['id'])
        lines = '\n'.join(codes['texts'][::-1])
        self.assertEqual(self.json('handoff', 'join', stdin=lines, code=1)['code'], 'password_required')
        self.assertEqual(self.json('handoff', 'join', '--password-file', str(self.data / 'password'), stdin=lines)['added'], 1)
        self.assertNotIn(base.PASSWORD, json.dumps(shown))


if __name__ == '__main__':
    unittest.main()
