"""Exercise the local Home Assistant package without Docker, a host network or real Supervisor options."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import uuid

from proxy_workbench import __version__
from proxy_workbench.vpn import container, home_assistant as app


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
                         {'config.yaml', 'Dockerfile', 'home_assistant.py', '.dockerignore'})
        config = json.loads((folder / 'config.yaml').read_bytes())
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
        self.assertEqual(run(dict(good, enabled=False)), 0)
        self.assertEqual(start.call_count, 2)
        self.assertEqual(list(self.root.iterdir()), [])
        for value in (password, link, reality):
            self.assertFalse(value in self.output.getvalue() or value in str(start.call_args))
