"""`proxy-workbench unblock`: private input, answers for people and programs, the foreground and its end."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench import __main__ as entry
from proxy_workbench.cli import completion
from proxy_workbench.base import i18n
# noqa: F401
from proxy_workbench.unblock.terminal import cli, commands as service_commands, shared as service_terminal
from proxy_workbench.unblock.service import (
    service, actions as service_actions, auto as service_auto, files as service_files, jobs as service_jobs,
    truth as service_truth,
)
from tests.unblock.service import test_unblock_service as base


ONE, TWO = base.link('One'), base.link('Two', 444)


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name).resolve()
        base.Session.alive, base.Session.gate = {'One', 'Two'}, None
        self.sessions, make = [], service.Service.__init__

        def init(found, *args, **options):
            make(found, *args, **options)
            found.tick = .02
            found.core = lambda: dict(installed=True, version='v1', download_bytes=20_000_000)
            found.tor_available = lambda: False

            def session(settings):
                self.sessions.append(base.Session(settings['kill_switch'], found._session_event))
                return self.sessions[-1]
            found.session = session
        for target, name, value in ((service.Service, '__init__', init), (i18n, 'LANG', 'en'), (service_terminal, 'POLL', .02),
                                    # These would ask sites, or the system for its way out.
                                    (service_truth, '_other_vpn', lambda: False),
                                    (service_truth, 'clock_wrong', mock.AsyncMock(return_value=False)),
                                    (service_auto, 'exit_address', mock.AsyncMock(return_value=None))):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def run_cli(self, *arguments, stdin='', code=0):
        out, err, source = io.StringIO(), io.StringIO(), io.StringIO(stdin)
        source.isatty = lambda: False
        with redirect_stdout(out), redirect_stderr(err), mock.patch.object(sys, 'stdin', source):
            try:
                found = entry.main(['unblock', *arguments, '--data', str(self.data)])
            except SystemExit as exc:
                found = exc.code
        self.assertEqual(found, code, out.getvalue() + err.getvalue())
        return out.getvalue(), err.getvalue()

    def json(self, *arguments, **options):
        return json.loads(self.run_cli(*arguments, '--json', **options)[0].splitlines()[-1])


class CommandTests(Case):
    def test_keys_come_from_a_pipe_or_a_file_and_never_from_an_argument(self):
        out, _ = self.run_cli('add', stdin=f'{ONE}\nnot a key\n')
        self.assertIn('Keys added: 1', out)
        self.assertIn('Line 2', out)
        path = self.data / 'keys.txt'
        path.write_text(TWO)
        self.assertEqual(self.json('add', '--file', str(path))['added'], 1)
        for arguments in (('add', ONE), ('subscribe', 'https://sub.example.org/secret-token'), ('add', '--key', ONE)):
            out, err = self.run_cli(*arguments, code=2)
            self.assertNotIn('ss://', out + err)
            self.assertNotIn('secret-token', out + err)

    def test_list_is_for_people_and_for_programs(self):
        self.assertIn('unblock add', self.run_cli('list')[0])
        self.run_cli('add', stdin=ONE)
        self.assertIn('ss/tcp/none  One', self.run_cli('list')[0])
        found = self.json('list')
        self.assertEqual([row['name'] for row in found['nodes']], ['One'])
        self.assertNotIn(base.PASSWORD, json.dumps(found))
        self.assertEqual(self.json('remove', found['nodes'][0]['id'])['removed'], 1)

    def test_status_does_not_count_the_servers_of_strangers_as_keys(self):
        from proxy_workbench.unblock.nodes.links import parse_link
        found = service.Service(self.data)
        node = parse_link(ONE)
        found.store.save_public([type(node)(node.name, node.options, 'public')])
        found.close()
        self.assertIn('Keys: 0, public servers: 1', self.run_cli('status')[0])
        self.run_cli('add', stdin=TWO)
        self.assertIn('Keys: 1, public servers: 1', self.run_cli('status')[0])

    def test_status_names_what_goes_through_the_connection(self):
        act = service.Service.act
        for device, browser, said in ((True, False, 'The whole computer uses the connection'), (False, True, 'take the proxy of the system'),
                                      (False, False, 'Only programs with this address')):
            def state(found, payload):
                reply = act(found, payload)
                if payload['action'] == 'state':
                    reply['session'] = dict(reply['session'], running=True, phase='connected', port=41234, device=device, system_proxy=browser)
                return reply
            with mock.patch.object(service.Service, 'act', state):
                self.assertRegex(self.run_cli('status')[0], r'Address: 127\.0\.0\.1:41234\. .*' + re.escape(said))

    def test_automatic_search_with_own_servers_only_never_agrees_to_strangers(self):
        self.run_cli('add', stdin=ONE)
        act, asked = service.Service.act, []

        def auto(found, payload):
            if payload['action'] == 'auto.start':
                asked.append(payload['allow_public'])
                return dict(ok=False, code='unavailable')
            return act(found, payload)
        with mock.patch.object(service.Service, 'act', auto):
            for more in (('--own', '--agree'), ('--agree',), ('--own',)):
                self.run_cli('up', '--auto', *more, '--json', code=1)
        self.assertEqual(asked, [False, True, False])

    def test_the_hint_names_the_keys_that_end_a_text_on_this_system(self):
        from proxy_workbench.unblock.terminal import shared
        for system, keys in (('nt', 'Ctrl+Z, Enter'), ('posix', 'Ctrl+D')):
            source, err = io.StringIO('x'), io.StringIO()
            source.isatty = lambda: True
            with mock.patch.object(shared.os, 'name', system), mock.patch.object(sys, 'stdin', source), redirect_stderr(err):
                self.assertEqual(shared.private_input(None, 'Paste the keys and press Ctrl+D.'), 'x')
            self.assertEqual(err.getvalue().strip(), f'Paste the keys and press {keys}.')

    def test_the_language_follows_the_application(self):
        with mock.patch.object(i18n, 'LANG', 'ru'):
            self.assertIn('Нет ключей', self.run_cli('up', code=1)[1])
            self.assertIn('подключиться', self.run_cli('--help')[0])
        self.assertIn('No keys yet', self.run_cli('up', code=1)[1])

    def test_a_failure_is_one_json_object_with_the_code(self):
        self.assertEqual(self.json('up', code=1), dict(ok=False, code='no_nodes'))
        self.assertEqual(self.json('warp', code=1), dict(ok=False, code='terms_required'))
        self.assertEqual(self.json('share', '0' * 16, '--client', 'happ', code=1), dict(ok=False, code='unknown_node'))

    def test_a_change_needs_a_yes(self):
        shown = dict(ok=True, changes=['create the file /etc/x'], warnings=[], fingerprint='SHA256:x', confirm='token')
        calls = []

        def act(found, payload):
            calls.append(payload['action'])
            return shown if payload['action'] == 'server.preview' else dict(ok=False, code='unavailable')
        fields = ('--host', '192.0.2.1', '--identity', '/key', '--host-key', 'ssh-ed25519 A', '--cover', 'example.org')
        with mock.patch.object(service.Service, 'act', act):
            out, err = self.run_cli('server', 'install', *fields, code=1)
            self.assertEqual(calls, ['server.preview'])
            self.assertIn('/etc/x', out)
            self.run_cli('server', 'remove', code=1)
            self.assertEqual(calls, ['server.preview'])
            self.run_cli('server', 'install', *fields, '--yes', code=1)
            self.assertEqual(calls[1:], ['server.preview', 'server.install'])

    def test_sharing_names_the_meeting_point_and_asks_who_hides_his_address(self):
        from proxy_workbench.unblock.service import promise as service_promise
        from proxy_workbench.unblock.sharing import friend, meeting
        from tests.unblock.sharing.test_meeting import FakeDoor
        from tests.unblock.sharing.test_unblock_friend import FakeCore, FakePorts

        def made(found):
            if found._friend is None:
                found._friend = friend.Sharing(found.data, ports=FakePorts(), core=lambda data: FakeCore(), door=FakeDoor, tick=3600)
                found._friend.meet(meeting.choose())
            return found._friend
        with mock.patch.object(service.Service, 'friend', made), mock.patch.object(cli, 'hold') as hold, \
                mock.patch.object(friend.portmap, 'own_networks', lambda outside: ()):
            out, _ = self.run_cli('sharing', 'start', '--yes')
            self.assertIn('through the meeting point realm.hy2.io', out)
            self.assertIn('hysteria2+realm://', out)
            self.assertNotIn('Ports on the router', out)
            self.enterContext(mock.patch.object(service_promise.Promise, 'hidden_wish', lambda found: True))
            hold.reset_mock()
            out, err = self.run_cli('sharing', 'start', '--yes', code=1)
            self.assertIn('Your guests and the sites they open will see it', out)
            self.assertIn('--agree', err)
            hold.assert_not_called()
            self.run_cli('sharing', 'start', '--yes', '--agree')
            hold.assert_called_once()

    def test_the_component_is_not_downloaded_silently(self):
        self.run_cli('add', stdin=ONE)
        make = service.Service.__init__

        def init(found, *args, **options):
            make(found, *args, **options)
            found.core = lambda: dict(installed=False, version=None, download_bytes=20_000_000)
        with mock.patch.object(service.Service, '__init__', init), \
                mock.patch('proxy_workbench.vpn.distribution.install', return_value=dict(ok=False, code='x')) as install:
            self.assertEqual(self.json('up', code=1)['code'], 'core_missing')
            install.assert_not_called()
            self.run_cli('up', '--install', code=1)
            install.assert_called_once()

    def test_share_writes_a_private_file_and_never_replaces_one(self):
        self.run_cli('add', stdin=ONE)
        ident = self.json('list')['nodes'][0]['id']
        self.assertIn('ss://', self.run_cli('share', ident, '--client', 'hiddify')[0])
        path = self.data / 'phone.txt'
        self.assertNotIn('ss://', self.run_cli('share', ident, '--client', 'hiddify', '--output', str(path))[0])
        self.assertIn('ss://', path.read_text())
        if os.name == 'posix':
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertIn('file_exists', self.run_cli('share', ident, '--client', 'hiddify', '--output', str(path), code=1)[1])

    def test_a_phone_without_a_key_needs_a_yes_to_strangers(self):
        self.assertEqual(self.json('share', '--find', code=1)['code'], 'consent_required')
        home = mock.patch.object(service_files, '_place', lambda accept: dict(host='192.0.2.1', network='192.0.2.0/24'))
        with home:                                          # wherever the tests run
            for more in ((), ('--page',), ('--advise',)):   # the text of this code names `--agree`
                self.assertEqual(self.json('share', '--group', 'strangers', *more, code=1)['code'], 'consent_required')
        self.assertEqual(self.json('share', '--group', 'proxies', '--agree', code=1)['code'], 'no_free_proxies')
        self.assertFalse(self.json('status')['options']['allow_public'])
        self.assertEqual(self.json('share', code=1)['code'], 'no_nodes')
        self.run_cli('add', stdin=ONE)
        ident = self.json('list')['nodes'][0]['id']
        self.assertEqual(self.json('share', ident, '--advise', '--country', 'ru')['clients'][0]['id'], 'karing')
        shared = json.loads(self.run_cli('share', '--group', 'own')[0])
        self.assertTrue(any(row.get('type') == 'shadowsocks' and row.get('password') == 'very-secret-password'
                            for row in shared.get('outbounds', [])))
        out, _ = self.run_cli('share')              # the applications and the next step, never the keys
        self.assertIn('Karing', out)
        self.assertIn('--page', out)
        self.assertNotIn('ss://', out)
        self.assertNotIn('very-secret-password', out)

    def test_the_wizard_shows_its_buttons(self):
        out, _ = self.run_cli('relay', 'status')
        self.assertIn('relay step check_network', out)
        self.assertEqual(self.json('relay', 'step', 'review', code=1)['entry']['state'], 'check_network')

    def test_every_action_of_the_command_line_exists(self):
        source = Path(cli.__file__).read_text('utf-8') + Path(service_commands.__file__).read_text('utf-8')
        used = set(re.findall(r"(?:client\.(?:act|job)|_approved)\(\s*(?:client, args, )?'([a-z_.]+)'", source))
        self.assertGreater(len(used), 55)
        self.assertLessEqual(used, service_jobs.ACTIONS.keys())

    def test_a_packaged_application_can_start_the_guard_of_the_dns_settings(self):
        from proxy_workbench.base import paths
        from proxy_workbench.network.dns import system_apply as system_dns_apply
        with mock.patch.object(paths, 'FROZEN', True):
            command = system_dns_apply._guard_command()
        with mock.patch.object(system_dns_apply.dns, 'guard_main', return_value=7) as guard:
            self.assertEqual(entry.main(command[1:]), 7)
        guard.assert_called_once()

    def test_completion_knows_the_commands(self):
        _, table = completion._grammar({})
        self.assertLessEqual({'add', 'up', 'down', 'server', 'report'}, set(table['after/unblock']))
        self.assertIn('--system-proxy', table['flags/unblock/up'])
        self.assertLessEqual({'address', 'modem', 'cloud', 'cdn', 'turn', 'tunnel', 'psiphon', 'volunteer', 'handoff',
                              'install', 'recover'}, set(table['after/unblock']))
        self.assertIn('--max-tries', table['flags/unblock/cloud/rotate'])


class ForegroundTests(Case):
    def in_background(self, action):
        thread = threading.Thread(target=action, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)

    def connected(self):
        base.until(lambda: self.sessions and self.sessions[-1].phase == 'on')

    def test_up_stays_until_ctrl_c_and_cleans_up(self):
        self.run_cli('add', stdin=ONE)

        closes = []

        def interrupt():
            self.connected()
            time.sleep(.2)
            closes.append(self.sessions[-1].closes)
            signal.raise_signal(signal.SIGINT)
        self.in_background(interrupt)
        out, _ = self.run_cli('up', '--mode', 'blocked', '--site', 'example.org', '--kill-switch')
        self.assertIn('Connected: One 20 ms', out)
        self.assertIn('127.0.0.1:41234', out)
        self.assertTrue(out.endswith('Disconnected\n'))
        session, = self.sessions
        self.assertEqual((session.phase, closes, session.options.domains), ('off', [True], ('example.org',)))
        self.assertFalse(session.closes, 'after Ctrl+C nothing is closed')

    def test_a_page_for_a_phone_stays_until_ctrl_c(self):
        from proxy_workbench.unblock.sharing import share_page
        self.run_cli('add', stdin=ONE)
        made, page = [], share_page.SharePage.start

        def interrupt():
            base.until(lambda: made)
            time.sleep(.2)
            signal.raise_signal(signal.SIGINT)
        self.in_background(interrupt)
        with mock.patch.object(share_page, 'addresses', return_value=[
                dict(host='127.0.0.1', name='lo', network='127.0.0.0/24')]), mock.patch.object(
                share_page.SharePage, 'start', lambda found: made.append(page(found)) or found):
            out, _ = self.run_cli('share', '--page', '--country', 'ru')     # without a group: the own keys
        self.assertIn('https://127.0.0.1:', out)
        self.assertIn('SHA-256 of the certificate of this page: ' + made[0].fingerprint, out)       # To compare with the warning of Safari.
        self.assertIn('Application for the phone: Karing, servers: 1.', out)
        self.assertEqual('closed', made[0].status()['state'])
        made.clear()

        def receive():
            base.until(lambda: made)
            made[0]._received = True
            made[0].close()
        self.in_background(receive)
        with mock.patch.object(share_page, 'addresses', return_value=[
                dict(host='127.0.0.1', name='lo', network='127.0.0.0/24')]), mock.patch.object(
                share_page.SharePage, 'start', lambda found: made.append(page(found)) or found):
            self.assertIn('The phone has received everything.', self.run_cli('share', '--page')[0])
        self.assertEqual(self.json('share', '--wifi', code=1)['code'], 'not_running')

    def test_the_computer_is_changed_only_by_an_explicit_flag(self):
        adapter, make = base.Adapter(), service.Service.__init__
        adapter.fields = {'HTTPEnable': 0}

        def init(found, *args, **options):
            make(found, *args, **options)
            found.manager = base.runtime._Manager(None, self.data / 'proxy', base.system_proxy.MacOS, adapter)
        self.run_cli('add', stdin=ONE)

        def interrupt():
            self.connected()
            time.sleep(.5)
            signal.raise_signal(signal.SIGINT)
        with mock.patch.object(service.Service, '__init__', init):
            self.in_background(interrupt)
            out, _ = self.run_cli('up')
            self.assertEqual(adapter.writes, [])
            self.assertNotIn('proxy settings', out)
            self.sessions.clear()
            self.in_background(interrupt)
            out, _ = self.run_cli('up', '--system-proxy')
        self.assertEqual(len(adapter.writes), 2)
        self.assertEqual(adapter.fields, {'HTTPEnable': 0})
        self.assertIn('were changed to 127.0.0.1:41234', out)
        self.assertIn('are back', out)

    def test_down_and_status_work_from_another_terminal(self):
        self.run_cli('add', stdin=ONE)
        seen = {}

        def other():
            self.connected()
            time.sleep(.2)
            found = service.Service(self.data)
            seen['phase'] = found.act({'action': 'state'})['session']['phase']
            seen['stop'] = found.act({'action': 'stop'})['ok']
            found.close()
        self.in_background(other)
        out, _ = self.run_cli('up', '--json')
        phases = [json.loads(line)['session']['phase'] for line in out.splitlines()]
        self.assertEqual((phases[-1], 'connected' in phases), ('stopped', True))
        self.assertEqual(seen, dict(phase='connected', stop=True))
        self.assertIn('There is no connection', self.run_cli('down')[0])

    def test_up_explains_why_nothing_works(self):
        base.Session.alive = set()
        self.run_cli('add', stdin=ONE)
        for answer, text in (('timeout', 'No key answered'), ('auth', 'refused the key')):
            with mock.patch.object(base.Session, 'answer', answer):
                out, err = self.run_cli('up', code=1)
            self.assertIn(text, err)
            self.assertNotIn('Connected', out)

    def test_up_only_app_options(self):
        from proxy_workbench.unblock.service import rules as service_rules
        program = self.data / 'browser'
        program.write_bytes(b'\x7fELF' + bytes(12))
        self.run_cli('add', stdin=ONE)
        # Conflicting --only-app and --apps-mode direct is refused.
        self.assertEqual(self.json('up', '--device', '--only-app', str(program), '--apps-mode', 'direct', code=1)['code'],
                         'invalid_option')
        with mock.patch.object(service_rules, 'told_apart', lambda: True):
            # Missing --device is refused.
            self.assertEqual(self.json('up', '--only-app', str(program), code=1)['code'], 'apps_need_device')
            # Empty list with --apps-mode only is refused.
            self.assertEqual(self.json('up', '--device', '--apps-mode', 'only', code=1)['code'], 'apps_required')
            # With --auto and missing --device, also refused cleanly.
            self.assertEqual(self.json('up', '--auto', '--only-app', str(program), code=1)['code'], 'apps_need_device')
            # With --device and --only-app, start receives apps_mode='only' and direct_apps=[path].
            seen = {}
            from proxy_workbench.unblock.service import service as svc
            orig_act = svc.Service.act

            def capture(found, payload):
                if payload.get('action') == 'start':
                    seen.update(payload)
                    return dict(ok=False, code='cancelled')
                return orig_act(found, payload)

            with mock.patch.object(svc.Service, 'act', capture):
                self.json('up', '--device', '--only-app', str(program), code=1)
            self.assertEqual(seen.get('apps_mode'), 'only')
            self.assertEqual(seen.get('direct_apps'), [str(program)])
            self.assertIs(seen.get('device'), True)
        # On macOS (told_apart False), refused with apps_unsupported.
        with mock.patch.object(service_rules, 'told_apart', lambda: False):
            self.assertEqual(self.json('up', '--device', '--only-app', str(program), code=1)['code'], 'apps_unsupported')


@unittest.skipUnless(base.LIVE and sys.platform != 'win32', 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class LiveTests(base.LiveTests):
    """The same road with the real core and separate processes."""
    test_from_a_pasted_key_to_the_second_node = test_no_core_survives_a_killed_owner = None

    def program(self, *arguments):
        code = ('import json, os, sys\nfrom proxy_workbench.unblock.terminal import cli; from proxy_workbench.unblock.service import service\nmake = service.Service.__init__\n'
                'def init(self, *a, **o):\n    make(self, *a, extra=json.loads(os.environ["EXTRA"]), **o)\n'
                'service.Service.__init__ = init\nsys.exit(cli.main(sys.argv[1:]))\n')
        return dict(args=[sys.executable, '-c', code, *arguments, '--data', str(self.data)], text=True,
                    cwd=base.ROOT.parent.parent, env=dict(os.environ, EXTRA=json.dumps(self.extra),
                                                         PROXY_WORKBENCH_LANG='en'))

    def test_up_status_and_a_termination_from_the_system(self):
        node = self.mihomo('First')[1]
        subprocess.run(**self.program('add'), input=node, check=True, capture_output=True, timeout=60)
        up = subprocess.Popen(**self.program('up', '--json'), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(up.stderr.close)
        self.addCleanup(up.stdout.close)
        self.addCleanup(up.wait)
        self.addCleanup(up.kill)
        for line in up.stdout:
            found = json.loads(line)
            self.assertTrue(found['ok'], line)
            view = found['session']
            if view['phase'] == 'connected' and view['port']:
                break
        self.assertEqual(self.request(view['port']), b'the target')
        shown = subprocess.run(**self.program('status'), capture_output=True, check=True, timeout=60).stdout
        self.assertIn('Connected First', shown)
        children = self.children(up.pid)
        up.send_signal(signal.SIGTERM)
        self.assertEqual(up.wait(30), 0, up.stderr.read())
        self.assertTrue(children)
        self.assertFalse(any(self.alive(pid) for pid in children))


if __name__ == '__main__':
    unittest.main()
