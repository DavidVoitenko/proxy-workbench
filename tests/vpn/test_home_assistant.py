"""Exercise the local Home Assistant package without Docker, a host network or real Supervisor options."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import signal
import tempfile
import unittest
from unittest import mock
from urllib.parse import quote
import uuid

from proxy_workbench import __version__
from proxy_workbench.unblock.service.service import Service
from proxy_workbench.vpn import container, home_assistant as app
from proxy_workbench.workspace import yaml as workspace_yaml


class LocalApp(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = io.StringIO()
        self.enterContext(redirect_stdout(self.output))
        self.enterContext(redirect_stderr(self.output))

    def test_package_uses_the_release_image_without_network_privileges(self):
        folder = self.root / 'pw_home'
        self.assertEqual(app.main([str(folder)]), 0)
        self.assertEqual(app.main([str(folder)]), 1)
        self.assertEqual(set(p.name for p in folder.iterdir()),
                         {'config.yaml', 'Dockerfile', 'home_assistant.py', '.dockerignore', 'translations'})
        config = json.loads((folder / 'config.yaml').read_bytes())
        expected_langs = {'en', 'ru', 'uk', 'de', 'es', 'fr', 'pt', 'it', 'pl', 'tr', 'zh-Hans', 'zh-Hant',
                          'ja', 'fa', 'ar', 'hi', 'id', 'vi', 'ko', 'ur', 'bn', 'uz', 'kk', 'az', 'my'}
        tr_files = sorted((folder / 'translations').iterdir())
        self.assertEqual({path.stem for path in tr_files}, expected_langs)
        english = workspace_yaml.loads_yaml((folder / 'translations' / 'en.yaml').read_text(encoding='utf-8'))
        for path in tr_files:
            with self.subTest(translation=path.name):
                data = workspace_yaml.loads_yaml(path.read_text(encoding='utf-8'))
                self.assertEqual(set(data), {'configuration', 'network'})
                self.assertEqual(set(data['configuration']), set(config['schema']))
                for item in data['configuration'].values():
                    self.assertEqual(set(item), {'name', 'description'})
                    self.assertTrue(all(isinstance(v, str) and v.strip() for v in item.values()))
                self.assertEqual(set(data['network']), set(config['ports']))
                for port_text in data['network'].values():
                    self.assertIsInstance(port_text, str)
                    self.assertTrue(port_text.strip())
                if path.stem != 'en':
                    for field in ('enabled', 'server', 'password'):
                        self.assertNotEqual(data['configuration'][field]['description'],
                                            english['configuration'][field]['description'])
                    self.assertNotEqual(data['network']['7890/tcp'], english['network']['7890/tcp'])
        self.assertEqual(config['boot'], 'manual')
        self.assertEqual(config['url'], 'https://github.com/DavidVoitenko/proxy-workbench')
        self.assertEqual(config['ports'], {'7890/tcp': None})
        self.assertIn('7890/tcp', config['ports_description'])
        self.assertEqual(config['options'], {'enabled': False})
        self.assertFalse(config['host_network'])
        self.assertFalse({'privileged', 'devices', 'docker_api', 'hassio_api', 'map'} & config.keys())
        self.assertEqual(config['schema']['server'], 'password?')
        self.assertEqual(config['schema']['password'], 'password?')
        dockerfile = (folder / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn(f'FROM ghcr.io/davidvoitenko/proxy-workbench:{__version__}\n', dockerfile)
        self.assertIn('RUN chmod 0644 /app/proxy_workbench/vpn/home_assistant.py\n', dockerfile)
        self.assertIn('proxy_workbench.vpn.home_assistant import run', dockerfile)
        self.assertNotIn('PW_VPN_KEY', dockerfile)
        script = (folder / 'home_assistant.py').read_bytes()
        compile(script, 'home_assistant.py', 'exec')
        self.assertEqual(script, Path(app.__file__).read_bytes())
        self.assertEqual(app.main(['--help']), 0)
        self.assertEqual(app.main([]), 2)

    def test_disabled_invalid_and_enabled_then_disabled(self):
        password = uuid.uuid4().hex
        link = f'vless://{uuid.uuid4()}@vpn.example.org:443?security=tls&type=tcp'
        pbk = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('=')
        reality = f'vless://{uuid.uuid4()}@vpn.example.org:443?security=reality&type=tcp&sni=example.com&pbk={pbk}&sid=01ab'
        good = dict(enabled=True, server=link, password=password)
        # Never touch the real uid or read options from the host.
        for op in ('setgroups', 'setgid', 'setuid'):
            self.enterContext(mock.patch.object(os, op, create=True))
        read = self.enterContext(mock.patch.object(app.wg, 'read_local_conf'))
        self.enterContext(mock.patch.object(os, 'environ', {}))
        real_temp = tempfile.TemporaryDirectory
        self.enterContext(mock.patch.object(tempfile, 'TemporaryDirectory', side_effect=lambda **_: real_temp(dir=self.root)))
        self.enterContext(mock.patch.object(container, 'working_folder'))
        prepare = self.enterContext(mock.patch.object(container, '_prepare', return_value=1))
        start = self.enterContext(mock.patch.object(container.cli, 'main', return_value=0))

        def run(options):
            read.return_value = json.dumps(options).encode(), []
            return app.run()

        self.assertEqual(run({}), 0)
        self.assertEqual(run(dict(good, enabled=False)), 0)
        for options in ([], dict(good, enabled=1), dict(good, server=None), dict(good, password=12),
                        dict(good, password='short'), dict(good, server=link + '&allowInsecure=1'),
                        dict(good, server=link.replace('vpn.example.org', '127.0.0.1')),
                        dict(good, server=link + '\n' + link), dict(good, server='https://vpn.example.org/list'),
                        dict(good, server=link.replace('tls', 'none')), dict(good, PW_VPN_STRANGERS='yes')):
            self.assertEqual(run(options), 1)
        prepare.assert_not_called()
        start.assert_not_called()
        self.assertEqual(run(good), 0)
        os.setuid.assert_called_with(10001)
        self.assertTrue(prepare.call_args.args[1]['PW_VPN_KEY'] == link)
        self.assertEqual(start.call_args.args[0][-2:], ['--listen', '7890'])
        self.assertIn('--kill-switch', start.call_args.args[0])
        self.assertIn('--no-system-proxy', start.call_args.args[0])
        self.assertNotIn(container.cli.PASSWORD, os.environ)
        self.assertNotIn('PROXY_WORKBENCH_DATA', os.environ)
        os.environ['PROXY_WORKBENCH_DATA'] = '/kept'
        self.assertEqual(run(dict(good, server=reality)), 0)
        self.assertEqual(os.environ.get('PROXY_WORKBENCH_DATA'), '/kept')
        for padded in (f'  {link}\n', f'\r\n\t{link} '):
            self.assertEqual(run(dict(good, server=padded)), 0)
            self.assertEqual(prepare.call_args.args[1]['PW_VPN_KEY'], link)
        self.assertEqual(run(dict(good, enabled=False)), 0)
        self.assertEqual(start.call_count, 4)
        self.assertEqual(list(self.root.iterdir()), [])
        for value in (password, link, reality):
            self.assertFalse(value in self.output.getvalue() or value in str(start.call_args))

    def test_rejects_legacy_numeric_loopback_and_unspecified_addresses(self):
        for host in ('127.1', '0177.0.0.1', '0x7f000001', '0x0'):
            link = f'vless://{uuid.uuid4()}@{host}:443?security=tls&type=tcp'
            with self.subTest(host=host), self.assertRaises(ValueError):
                app.settings(json.dumps(dict(enabled=True, server=link, password=uuid.uuid4().hex)))

    def test_rejects_smuggled_links_and_proxies(self):
        uid = str(uuid.uuid4())
        base = f'vless://{uid}@vpn.example.org:443?security=tls&type=tcp'
        password = uuid.uuid4().hex
        smuggled = (
            f'{base}&x= vless://{uid}@127.0.0.1:1080?security=none&type=tcp',
            f'{base}&x=vless://{uid}@127.0.0.1:1080?security=none&type=tcp',
            f'{base},vless://{uid}@127.0.0.1:1080?security=none&type=tcp',
            f'{base}&x= http://1.2.3.4:8080',
            f'{base}&x= socks5://1.2.3.4:1080',
            f'{base}&x=socks5://1.2.3.4:1080',
            f'{base}&x=ss://{base64.b64encode(b"none:").decode()}@evil.example.org:8388',
        )
        for server in smuggled:
            with self.subTest(server=server):
                raw = json.dumps(dict(enabled=True, server=server, password=password)).encode()
                with self.assertRaises(ValueError):
                    app.settings(raw)
        # Also verify a valid link adds exactly that single VLESS node through Service. A copied line break around it does no harm.
        env = app.settings(json.dumps(dict(enabled=True, server=f' {base}\n', password=password)).encode())
        with tempfile.TemporaryDirectory() as data:
            svc = Service(data)
            try:
                self.assertTrue(svc.act(dict(action='add', text=env['PW_VPN_KEY']))['ok'])
                nodes = svc.act(dict(action='state'))['nodes']
                self.assertEqual([(n['kind'], n['server'], n['port'], n['security']) for n in nodes],
                                 [('vless', 'vpn.example.org', 443, 'tls')])
            finally:
                svc.close()

    def test_rejects_unsafe_xhttp_download_and_trailing_dot_localhost(self):
        uid = str(uuid.uuid4())
        password = uuid.uuid4().hex
        for host in ('localhost.', 'sub.localhost.'):
            with self.subTest(host=host):
                server = f'vless://{uid}@{host}:443?security=tls&type=tcp'
                raw = json.dumps(dict(enabled=True, server=server, password=password)).encode()
                with self.assertRaises(ValueError):
                    app.settings(raw)
        bad_extras = (
            {'downloadSettings': {'address': 'vpn.example.org', 'port': 443, 'security': 'tls',
                                  'tlsSettings': {'allowInsecure': True}}},
            {'downloadSettings': {'address': 'vpn.example.org', 'port': 80, 'security': 'none'}},
            {'downloadSettings': {'address': '127.0.0.1', 'port': 443, 'security': 'tls'}},
            {'downloadSettings': {'address': 'localhost.', 'port': 443, 'security': 'tls'}},
        )
        for extra in bad_extras:
            with self.subTest(extra=extra):
                server = (f'vless://{uid}@vpn.example.org:443?security=tls&type=xhttp&sni=vpn.example.org'
                          f'&extra={quote(json.dumps(extra), safe="")}')
                raw = json.dumps(dict(enabled=True, server=server, password=password)).encode()
                with self.assertRaises(ValueError):
                    app.settings(raw)
        good_extra = {'downloadSettings': {'address': 'vpn.example.org', 'port': 443, 'security': 'tls',
                                           'tlsSettings': {'serverName': 'vpn.example.org'}}}
        good_server = (f'vless://{uid}@vpn.example.org:443?security=tls&type=xhttp&sni=vpn.example.org'
                       f'&extra={quote(json.dumps(good_extra), safe="")}')
        self.assertIsNotNone(app.settings(json.dumps(dict(enabled=True, server=good_server, password=password)).encode()))

    def test_build_cleans_up_folder_on_write_failure(self):
        for fail_at in (2, 6):
            folder = self.root / f'pw_home_fail_{fail_at}'
            real_publish = app.publish_private_file
            calls = 0

            def fail_nth(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == fail_at:
                    raise OSError('disk full')
                return real_publish(*args, **kwargs)

            with self.subTest(fail_at=fail_at):
                with mock.patch.object(app, 'publish_private_file', side_effect=fail_nth):
                    self.assertEqual(app.main([str(folder)]), 1)
                self.assertFalse(folder.exists())
                self.assertEqual(app.main([str(folder)]), 0)

    def test_build_refuses_swapped_folder_before_translations(self):
        folder = self.root / 'pw_home_swap'
        moved = self.root / 'pw_home_moved'
        decoy = self.root / 'pw_home_decoy'
        real_publish = app.publish_private_file
        calls = 0

        def swap_after_config(*args, **kwargs):
            nonlocal calls
            result = real_publish(*args, **kwargs)
            calls += 1
            if calls == 4:
                folder.rename(moved)
                decoy.mkdir()
                if os.name != 'nt':
                    folder.symlink_to(decoy)
                else:
                    decoy.rename(folder)
            return result

        with mock.patch.object(app, 'publish_private_file', side_effect=swap_after_config):
            self.assertEqual(app.main([str(folder)]), 1)
        target_dir = decoy if decoy.exists() else folder
        self.assertEqual(list(target_dir.iterdir()), [])

    @unittest.skipUnless(os.name == 'posix', 'Requires POSIX SIGTERM delivery')
    def test_run_cleans_up_temp_folder_on_sigterm_during_prepare(self):
        password = uuid.uuid4().hex
        link = f'vless://{uuid.uuid4()}@vpn.example.org:443?security=tls&type=tcp'
        options = json.dumps(dict(enabled=True, server=link, password=password)).encode()
        for op in ('setgroups', 'setgid', 'setuid'):
            self.enterContext(mock.patch.object(os, op, create=True))
        self.enterContext(mock.patch.object(app.wg, 'read_local_conf', return_value=(options, [])))
        self.enterContext(mock.patch.object(os, 'environ', {'PROXY_WORKBENCH_DATA': '/kept'}))
        real_temp = tempfile.TemporaryDirectory
        self.enterContext(mock.patch.object(tempfile, 'TemporaryDirectory', side_effect=lambda **_: real_temp(dir=self.root)))
        self.enterContext(mock.patch.object(container, 'working_folder'))
        start = self.enterContext(mock.patch.object(container.cli, 'main', return_value=0))
        created = []
        sentinel_calls = []

        def sentinel(_signum, _frame):
            sentinel_calls.append(True)

        previous = signal.signal(signal.SIGTERM, sentinel)
        self.addCleanup(signal.signal, signal.SIGTERM, previous)

        def interrupt_prepare(data, _env):
            folder = Path(data)
            created.append(folder)
            self.assertTrue(folder.is_dir())
            os.kill(os.getpid(), signal.SIGTERM)
            return 1

        with mock.patch.object(container, '_prepare', side_effect=interrupt_prepare):
            with self.assertRaises(SystemExit) as caught:
                app.run()

        self.assertEqual(caught.exception.code, 128 + signal.SIGTERM)
        self.assertEqual(sentinel_calls, [])
        self.assertIs(signal.getsignal(signal.SIGTERM), sentinel)
        self.assertEqual(len(created), 1)
        self.assertFalse(created[0].exists())
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertNotIn(container.cli.PASSWORD, os.environ)
        self.assertEqual(os.environ.get('PROXY_WORKBENCH_DATA'), '/kept')
        start.assert_not_called()
