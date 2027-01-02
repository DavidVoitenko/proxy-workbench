"""Both chat-proxy commands run against a local Docker double."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
import re
import ssl
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.gateway import chat_proxy as chat
from proxy_workbench.integrations import whatsapp_proxy as wa
from proxy_workbench.unblock.sharing import share
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]
HOST = '192.168.40.2'
DOMAIN = 'relay.example.org'
WA = ['whatsapp', '--host', HOST]
SIGNAL = ['signal', '--host', HOST, '--domain', DOMAIN]
ID = 'c' * 64
DOCKER = wa._docker     # The fixture replaces it.


class Docker:
    def __init__(self):
        self.calls = []
        self.row = self.image = None
        self.health = 'healthy'

    def __call__(self, kind, cmd, *args):
        self.calls.append((kind, cmd, *args))
        if cmd == 'pull':
            self.image = dict(Os='linux', Architecture='amd64', RepoDigests=[args[-1]],
                              Id='sha256:' + (wa._PINS['amd64'][1] if 'whatsapp' in args[-1] else 'd' * 64))
            return args[-1].encode()
        if cmd == 'inspect':
            obj = self.row if kind == 'container' else self.image
            if not obj or kind == 'container' and args[0] not in (obj['Id'], obj['Name'][1:]):
                raise wa.Error('docker_failed')
            return json.dumps([obj]).encode()

        assert kind == 'container'
        if cmd == 'create':
            if self.row:
                raise wa.Error('docker_failed')
            labels = dict(args[i + 1].split('=', 1) for i, flag in enumerate(args) if flag == '--label')
            config = dict(Labels=labels, User='haproxy', Entrypoint=['docker-entrypoint.sh'],
                          Cmd=['/usr/local/bin/start.sh'])
            if '--entrypoint' in args:
                entry, image, *command = args[args.index('--entrypoint') + 1:]
                config.update(Entrypoint=[entry], Cmd=command, Image=image)
            ports, mounts = {}, []
            for n, arg in enumerate(args):
                if arg == '--publish':
                    ip, port, dest = args[n + 1].split(':')
                    ports[dest] = [dict(HostIp=ip, HostPort=port)]
                if arg == '--mount':
                    mode, src, dest, access = args[n + 1].split(',')
                    mounts.append(dict(Source=src.split('=')[1], Destination=dest.split('=')[1],
                                       RW=access != 'readonly', Type=mode.split('=')[1]))
            self.row = dict(Id=ID, Name='/' + args[args.index('--name') + 1], Config=config,
                            Image=self.image['Id'], Mounts=mounts,
                            HostConfig=dict(NetworkMode='bridge', Privileged=False, PublishAllPorts=False,
                                            ReadonlyRootfs='--read-only' in args,
                                            RestartPolicy=dict(Name='no'), PortBindings=ports),
                            NetworkSettings=dict(Ports=ports.copy()),
                            State=dict(Running=False, Status='created', Health=dict(Status=self.health)))
        elif cmd in ('start', 'stop', 'rm'):
            assert args[-1] == self.row['Id']
            if cmd == 'rm':
                self.row = None
            else:
                self.row['State'].update(Running=cmd == 'start', Status='running' if cmd == 'start' else 'exited')
        else:
            raise AssertionError(cmd)
        return ID.encode()


class ChatProxy(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.docker = Docker()
        self.enterContext(patch.object(chat, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(wa, '_arch', return_value='amd64'))
        self.enterContext(patch.object(wa, '_docker', self.docker))
        self.local = self.enterContext(patch.object(chat, 'socket')).socket.return_value.__enter__.return_value
        self.context = self.enterContext(patch.object(chat.tls, 'default_context')).return_value

    def cli(self, options, *more, error=None, text=False):
        with redirect_stdout(StringIO()) as output:
            result = __main__.main(['chat-proxy', *options, *more, *([] if text else ['--json'])])
        body = output.getvalue()
        if error:
            self.assertEqual((result, json.loads(body)), (2, dict(ok=False, error=error)))
        else:
            self.assertEqual(result, 0, body)
        return body if text else json.loads(body)

    def test_a_slow_line_has_time_to_download_the_image(self):
        seen = []

        def run(command, **options):
            seen.append((command[5:7], options['timeout']))
            return SimpleNamespace(returncode=0, stdout=b'done')

        with patch.object(wa.subprocess, 'run', run), patch.object(wa.Path, 'is_file', return_value=True):
            DOCKER('image', 'pull', '--quiet', 'example')
            DOCKER('container', 'inspect', 'example')
        self.assertEqual(seen, [(['image', 'pull'], 1800), (['container', 'inspect'], 30)])

    def test_preview_offline_and_confirm_bound_to_service_host_and_arch(self):
        wa_plan = self.cli(WA)
        plan = self.cli(SIGNAL)
        self.assertTrue(plan['preview'] and wa_plan['preview'])
        self.assertEqual(plan['destinations'][0], 'chat.signal.org')
        self.assertEqual(len(plan['destinations']), 14)
        self.assertTrue(all(d.endswith('.signal.org') for d in plan['destinations']))
        self.assertEqual(wa_plan['destinations'], ['g.whatsapp.net', 'whatsapp.net'])
        for flags, review in ((SIGNAL, wa_plan['plan_id']), (WA, plan['plan_id']),
                              (WA, wa._plan(HOST, 'amd64')['plan_id']),
                              (WA[:-1] + ['10.0.0.3'], wa_plan['plan_id']),
                              (SIGNAL[:-1] + ['other.example.org'], plan['plan_id'])):
            self.cli(flags, '--confirm', review, error='plan_changed')
        with patch.object(wa, '_arch', return_value='arm64'):
            self.cli(SIGNAL, '--confirm', plan['plan_id'], error='plan_changed')
        with patch.object(chat.sys, 'platform', 'darwin'):
            self.cli(WA, '--confirm', wa_plan['plan_id'], error='linux_docker_required')
        self.cli(WA, '--confirm', error='plan_id_required')
        self.assertEqual(self.docker.calls, [])
        self.local.connect.assert_not_called()

    def test_reject_unsafe_addresses_arguments_and_changed_relay_before_docker(self):
        for host in ('127.0.0.1', '0.0.0.0', '::', '169.254.169.254', '224.0.0.1', '10.0.0.1:9443', '--host='):
            self.cli(['signal', '--host=' + host, '--domain', DOMAIN], error='invalid_server_address')
        self.cli(['whatsapp', '--host', '8.8.8.8'], error='private_address_required')
        for domain in ('../etc', 'localhost', '1.2.3.4', 'a@b.org', 'a.com,x=1', 'a.b/..', 'a.b\n',
                       'x.example.com:443', 'p.' + 'x' * 64 + '.org', 'a.' * 126 + 'com'):
            self.cli(SIGNAL[:-1] + [domain], error='invalid_domain')
        with patch.object(chat, '_RELAY', chat._RELAY.replace('deny;', 'signal-service;')):
            self.cli(SIGNAL, error='relay_mismatch')
        self.cli(SIGNAL, '--stop', ID[:12], error='invalid_container')
        self.assertEqual(self.docker.calls, [])

    def test_whatsapp_pinned_pull_health_terminal_qr_and_stop(self):
        plan = self.cli(WA)
        self.docker.health = 'starting'

        def healthy(_seconds):
            self.docker.row['State']['Health']['Status'] = 'healthy'

        with patch.object(chat.time, 'sleep', side_effect=healthy) as wait:
            text = self.cli(WA, '--confirm', plan['plan_id'], text=True)
        wait.assert_called_once()
        self.assertEqual(self.docker.calls[0], ('image', 'pull', '--quiet', '--platform', 'linux/amd64', plan['image']))
        self.assertRegex(plan['image'], r'^facebook/whatsapp_proxy@sha256:[a-f0-9]{64}$')
        create = self.docker.calls[2]
        self.assertEqual(create[-1], plan['image_id'])
        self.assertIn('--pull=never', create)
        self.assertIn('nofile=65536:65536', create)
        self.assertEqual(set(self.docker.row['NetworkSettings']['Ports']), {'443/tcp', '587/tcp'})
        stop, link, *rows = text.splitlines()
        self.assertEqual(stop.split(), ['proxy-workbench', 'chat-proxy', *WA, '--stop', ID])
        self.assertEqual(link, f'https://wa.me/proxy?host={HOST}&chatPort=443&mediaPort=587&chatTLS=true')
        actual = []
        for line in rows:
            halves = [' ▄▀█'.index(cell) for cell in line.removeprefix('\033[30;107m').removesuffix('\033[0m')]
            actual.extend([[bool(value & mask) for value in halves[4:-4]] for mask in (2, 1)])
        self.assertEqual(actual[4:-5], share.qr_matrix(link))
        self.assertTrue(self.cli(WA, '--status')['ready'])
        self.assertTrue(self.cli(WA, '--stop', ID)['removed'])
        self.assertIsNone(self.docker.row)
        self.local.connect.assert_not_called()

    def test_signal_digest_only_read_only_tls_and_fixed_upstreams(self):
        plan = self.cli(SIGNAL)
        report = self.cli(SIGNAL, '--confirm', plan['plan_id'])
        self.assertEqual(report['link'], 'https://signal.tube/#' + DOMAIN)
        self.assertEqual(report['qr_svg'], share.qr_svg(report['link']))
        self.assertEqual(self.docker.calls[0][-1], plan['image'])
        self.assertRegex(plan['image'], r'^nginx@sha256:[a-f0-9]{64}$')
        create = self.docker.calls[2]
        self.assertIn(plan['image'], create)
        self.assertIn('--pull=never', create)
        self.assertIn('--cap-drop=ALL', create)
        self.assertNotIn('--privileged', create)
        self.assertEqual(self.docker.row['NetworkSettings']['Ports'],
                         {'443/tcp': [dict(HostIp=HOST, HostPort='443')]})
        self.assertEqual([m['Source'] for m in self.docker.row['Mounts']], plan['tls_files_read_only'])
        self.assertTrue(all(not m['RW'] for m in self.docker.row['Mounts']))
        config = create[-1]
        self.assertEqual(hashlib.sha256(config.encode()).hexdigest(), plan['config_sha256'])
        self.assertRegex(config, r'default\s+deny;')
        self.assertIn('server 127.0.0.1:9;', config)
        self.assertIn('listen 127.0.0.1:4433;', config)
        self.assertIn('ssl_preread', config)
        self.assertNotIn(DOMAIN, config)
        self.assertEqual(re.findall(r'server (\S+):443;', config), plan['destinations'])
        self.local.bind.assert_called_once_with((HOST, 0))
        self.local.connect.assert_called_once_with((HOST, 443))
        self.context.wrap_socket.assert_called_once_with(self.local, server_hostname=DOMAIN)
        self.assertEqual(self.cli(SIGNAL, '--status')['container'], ID)
        self.assertTrue(self.cli(SIGNAL, '--stop', ID)['removed'])
        self.assertIsNone(self.docker.row)
        self.assertEqual(self.docker.calls[-1], ('container', 'rm', ID))

    def test_interactive_confirmation_requires_a_terminal_and_explicit_yes(self):
        with patch.object(chat.sys, 'stdin', create=True) as stdin, patch.object(chat.sys, 'stdout', create=True) as out:
            stdin.isatty.return_value = out.isatty.return_value = True
            with patch('builtins.input', return_value='no'), redirect_stdout(StringIO()) as output:
                self.assertEqual(__main__.main(['chat-proxy', *WA, '--confirm']), 2)
                self.assertIn('"preview": true', output.getvalue())
                self.assertIn('cancelled', output.getvalue())
            self.assertFalse(self.docker.calls)
            with patch('builtins.input', return_value='yes'):
                self.assertIn('https://wa.me/', self.cli(WA, '--confirm', text=True))

    def test_refuse_wrong_images_before_creating_any_container(self):
        for options in (WA, SIGNAL):
            plan = self.cli(options)
            with patch.object(wa, '_inspect', return_value=dict(Os='linux', Architecture='amd64',
                                                              Id='sha256:' + '0' * 64, RepoDigests=['nginx:latest'])):
                self.cli(options, '--confirm', plan['plan_id'], error='image_mismatch')
        self.assertTrue(all(call[1] == 'pull' for call in self.docker.calls))

    def test_refuse_collision_wrong_container_or_mutated_mounts(self):
        digest = self.cli(SIGNAL)['plan_id']
        self.cli(SIGNAL, '--confirm', digest)
        self.cli(SIGNAL, '--confirm', digest, error='docker_failed')
        self.cli(SIGNAL, '--stop', '0' * 64, error='docker_failed')
        for obj, change in [(self.docker.row, dict(Image='sha256:' + '0' * 64)),
                            (self.docker.row['Config'], dict(Labels={})),
                            (self.docker.row['Config'], dict(Cmd=['echo'])),
                            (self.docker.row['Mounts'][0], dict(RW=True)),
                            (self.docker.row['HostConfig'], dict(Privileged=True))]:
            with patch.dict(obj, change):
                self.cli(SIGNAL, '--stop', ID, error='container_changed')
        with patch.dict(self.docker.row['NetworkSettings']['Ports'], {'80/tcp': [{}]}):
            self.cli(SIGNAL, '--stop', ID, error='bindings_changed')
        self.assertTrue(self.docker.row['State']['Running'])
        self.assertFalse(any(call[1] in ('rm', 'stop') for call in self.docker.calls))

    def test_tls_failure_timeout_and_interruption_remove_only_our_id(self):
        self.context.wrap_socket.side_effect = ssl.SSLCertVerificationError('internal detail')
        self.cli(SIGNAL, '--confirm', self.cli(SIGNAL)['plan_id'], error='certificate_mismatch')
        self.assertIsNone(self.docker.row)
        self.docker.health = 'starting'
        with patch.object(chat, 'time') as clock:
            clock.monotonic.side_effect = (0, 60)
            self.cli(WA, '--confirm', self.cli(WA)['plan_id'], error='not_ready')
        self.assertIsNone(self.docker.row)
        self.context.wrap_socket.side_effect = KeyboardInterrupt
        self.cli(SIGNAL, '--confirm', self.cli(SIGNAL)['plan_id'], error='cancelled')
        self.assertIsNone(self.docker.row)
        self.assertEqual([call for call in self.docker.calls if call[1] == 'rm'],
                         [('container', 'rm', '--force', ID)] * 3)

    def test_bad_inspection_or_output_does_not_leave_signal_running(self):
        plan = self.cli(SIGNAL)
        with patch.object(chat, 'qr_svg', side_effect=KeyboardInterrupt):
            self.cli(SIGNAL, '--confirm', plan['plan_id'], error='cancelled')
        self.assertIsNone(self.docker.row)
        with patch.object(wa, '_docker', return_value=b'[false]'):
            self.cli(SIGNAL, '--status', error='invalid_docker_response')

    def test_creation_followed_by_bad_bindings_removes_only_new_id(self):
        def bad_binding(*command):
            result = self.docker(*command)
            if command[:2] == ('container', 'start'):
                self.docker.row['NetworkSettings']['Ports']['443/tcp'] = [dict(HostIp='0.0.0.0', HostPort='443')]
            return result

        with patch.object(wa, '_docker', side_effect=bad_binding):
            self.cli(SIGNAL, '--confirm', self.cli(SIGNAL)['plan_id'], error='bindings_changed')
        self.assertEqual(self.docker.calls[-1], ('container', 'rm', '--force', ID))
        self.assertIsNone(self.docker.row)
        self.local.connect.assert_not_called()

    def test_failed_or_unconfirmed_deletion_is_reported(self):
        def refused(*command):
            if command[:2] == ('container', 'rm'):
                raise wa.Error('docker_failed')
            return self.docker(*command)

        self.context.wrap_socket.side_effect = ssl.SSLCertVerificationError()
        with patch.object(wa, '_docker', side_effect=refused):
            self.cli(SIGNAL, '--confirm', self.cli(SIGNAL)['plan_id'], error='cleanup_unconfirmed')
        self.assertEqual(self.cli(SIGNAL, '--status')['container'], ID)
        self.assertTrue(self.cli(SIGNAL, '--stop', ID)['removed'])

    def test_signal_retries_only_the_local_tls_check(self):
        self.local.connect.side_effect = [ConnectionRefusedError, None]
        with patch.object(chat.time, 'sleep') as pause:
            report = self.cli(SIGNAL, '--confirm', self.cli(SIGNAL)['plan_id'])
        pause.assert_called_once()
        self.assertTrue(report['ready'])
        self.assertEqual([call[1] for call in self.docker.calls if call[1] != 'inspect'], ['pull', 'create', 'start'])

    def test_non_linux_interactive_confirm_does_not_prompt(self):
        with (patch.object(chat.sys, 'platform', 'darwin'),
              patch.object(chat.sys, 'stdin', create=True) as stdin,
              patch.object(chat.sys, 'stdout', create=True) as out,
              patch('builtins.input') as ask):
            stdin.isatty.return_value = out.isatty.return_value = True
            with redirect_stdout(StringIO()) as output:
                code = __main__.main(['chat-proxy', *WA, '--confirm'])
            self.assertEqual((code, json.loads(output.getvalue())),
                             (2, dict(ok=False, error='linux_docker_required')))
            ask.assert_not_called()
        self.assertEqual(self.docker.calls, [])

    def test_null_mounts_or_labels_report_container_changed(self):
        plan = self.cli(SIGNAL)
        self.cli(SIGNAL, '--confirm', plan['plan_id'])
        with patch.dict(self.docker.row, {'Mounts': None}):
            self.cli(SIGNAL, '--stop', ID, error='container_changed')
        with patch.dict(self.docker.row['Config'], {'Labels': None}):
            self.cli(SIGNAL, '--stop', ID, error='container_changed')
        self.assertTrue(self.docker.row['State']['Running'])

    def test_forced_cleanup_with_empty_output_reports_cleanup_unconfirmed(self):
        def silent_rm(*command):
            result = self.docker(*command)
            if command[:3] == ('container', 'rm', '--force'):
                return b''
            return result

        self.context.wrap_socket.side_effect = ssl.SSLCertVerificationError()
        with patch.object(wa, '_docker', side_effect=silent_rm):
            self.cli(SIGNAL, '--confirm', self.cli(SIGNAL)['plan_id'], error='cleanup_unconfirmed')

    def test_unsupported_architecture_rejected_before_docker(self):
        with patch.object(wa, '_arch', return_value='mips64'):
            self.cli(WA, error='unsupported_architecture')
            self.cli(SIGNAL, error='unsupported_architecture')
        self.assertEqual(self.docker.calls, [])

    def test_signal_accepts_public_ipv4(self):
        options = ['signal', '--host', '93.184.216.34', '--domain', DOMAIN]
        plan = self.cli(options)
        self.assertTrue(plan['preview'])
        self.assertEqual(plan['host'], '93.184.216.34')
        report = self.cli(options, '--confirm', plan['plan_id'])
        self.assertTrue(report['ready'])
        self.assertEqual(report['link'], 'https://signal.tube/#' + DOMAIN)
        self.assertEqual(self.docker.row['NetworkSettings']['Ports'],
                         {'443/tcp': [dict(HostIp='93.184.216.34', HostPort='443')]})
        self.assertTrue(self.cli(options, '--stop', ID)['removed'])
        self.assertIsNone(self.docker.row)

    def test_startup_failed_and_stop_edge_cases(self):
        for options in (WA, SIGNAL):
            def exit_on_start(*command):
                result = self.docker(*command)
                if command[:2] == ('container', 'start'):
                    self.docker.row['State'].update(Running=False, Status='exited')
                return result

            with self.subTest(service=options[0]), patch.object(wa, '_docker', side_effect=exit_on_start):
                self.cli(options, '--confirm', self.cli(options)['plan_id'], error='startup_failed')
            self.assertIsNone(self.docker.row)
            self.assertEqual(self.docker.calls[-1], ('container', 'rm', '--force', ID))

        plan = self.cli(SIGNAL)
        self.cli(SIGNAL, '--confirm', plan['plan_id'])
        self.docker.row['State'].update(Running=False, Status='exited')
        self.docker.calls.clear()
        self.assertTrue(self.cli(SIGNAL, '--stop', ID)['removed'])
        self.assertFalse(any(call[1] == 'stop' for call in self.docker.calls))
        self.assertEqual(self.docker.calls[-1], ('container', 'rm', ID))

        self.cli(SIGNAL, '--confirm', plan['plan_id'])

        def ignore_stop(*command):
            if command[:2] == ('container', 'stop'):
                return ID.encode()
            return self.docker(*command)

        self.docker.calls.clear()
        with patch.object(wa, '_docker', side_effect=ignore_stop):
            self.cli(SIGNAL, '--stop', ID, error='stop_unconfirmed')
        self.assertFalse(any(call[1] == 'rm' for call in self.docker.calls))

        def silent_rm(*command):
            result = self.docker(*command)
            if command[:2] == ('container', 'rm'):
                return b''
            return result

        with patch.object(wa, '_docker', side_effect=silent_rm):
            self.cli(SIGNAL, '--stop', ID, error='cleanup_unconfirmed')

    def test_completion_and_docs_rules(self):
        from proxy_workbench.cli import completion

        _, table = completion._grammar({})
        self.assertIn('chat-proxy', table['root'])
        self.assertEqual(table['after/chat-proxy'], ['signal', 'whatsapp'])
        wa_flags = {'--confirm', '--host', '--status', '--stop', '--json'}
        self.assertTrue(wa_flags <= set(table['flags/chat-proxy/whatsapp']))
        self.assertTrue((wa_flags | {'--domain'}) <= set(table['flags/chat-proxy/signal']))

        en_end = ('Something does not work? Ask an AI or write to the project on '
                  '[Telegram](https://t.me/david1799) or '
                  '[GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).')
        ru_end = ('Не получилось? Спросите ИИ или напишите проекту в '
                  '[Telegram](https://t.me/david1799) или на '
                  '[GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).')
        pairs = (
            ('docs/gateway/whatsapp-proxy.md', 'docs/gateway/whatsapp-proxy.ru.md', 'proxies', '35'),
            ('docs/start/whatsapp.md', 'docs/start/whatsapp.ru.md', 'open', '30'),
            ('docs/start/signal.md', 'docs/start/signal.ru.md', 'open', '31'),
            ('docs/start/telegram.md', 'docs/start/telegram.ru.md', 'open', '7'),
        )
        for en_path, ru_path, entrance, order in pairs:
            for rel, lang, end in ((en_path, 'en', en_end), (ru_path, 'ru', ru_end)):
                with self.subTest(doc=rel):
                    text = (ROOT / rel).read_text(encoding='utf-8')
                    self.assertNotIn('\u2014', text)
                    self.assertTrue(text.rstrip().endswith(end))
                    fm = dict(re.findall(r'^(layout|lang|entrance|order):\s*(.+?)\s*$',
                                         text.split('---', 2)[1], re.M))
                    self.assertEqual(fm, dict(layout='guide', lang=lang, entrance=entrance, order=order))
