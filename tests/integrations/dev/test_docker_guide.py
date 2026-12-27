"""Read-only Docker daemon proxy snippets and container-via-VPN Compose files."""
from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n
from proxy_workbench.base.local_network import LocalHTTPServer
from proxy_workbench.integrations.dev import docker_guide, tools
from tests.gateway.test_launch_local import Fixture
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[3]


class DockerGuideTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        env = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP') if k in os.environ}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), PROXY_WORKBENCH_DATA=str(self.data))
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.enterContext(patch.object(tools, '_session', return_value={}))
        self.server = LocalHTTPServer(('127.0.0.1', 0), Fixture)
        self.server.calls = []
        self.server.status = 200, b'{"available":1}'
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_port
        os.environ['PROXY_WORKBENCH_GATEWAY_PORT'] = str(self.port)

    def test_daemon_and_compose_snippets_include_undo_and_no_secrets(self):
        daemon_linux = docker_guide.daemon_snippet(self.port, platform='linux')
        self.assertIn('/etc/systemd/system/docker.service.d/http-proxy.conf', daemon_linux)
        self.assertIn(f'http://127.0.0.1:{self.port}', daemon_linux)
        self.assertIn('sudo rm -f /etc/systemd/system/docker.service.d/http-proxy.conf', daemon_linux)
        self.assertIn('never edits system files', daemon_linux)

        daemon_mac = docker_guide.daemon_snippet(self.port, platform='darwin')
        self.assertIn('Docker Desktop', daemon_mac)

        compose = docker_guide.compose_snippet(self.port, platform='linux')
        self.assertIn('internal: true', compose)
        self.assertIn('condition: service_healthy', compose)
        self.assertIn('PROXY_WORKBENCH_VPN_PASSWORD', compose)
        self.assertIn('host.docker.internal', compose)
        self.assertIn('docker compose -f compose.container-via-vpn.yml down', compose)

    def test_invalid_port_and_section_are_rejected(self):
        for bad in (0, 70000, -1, True):
            with self.assertRaises(ValueError):
                docker_guide.daemon_snippet(bad)
        with self.assertRaises(ValueError):
            docker_guide.render(self.port, section='unknown')

    def test_cli_docker_prints_readonly_guide_without_creating_files(self):
        for section, expected in (
            ('all', ('docker.service.d', 'internal: true')),
            ('daemon', ('docker.service.d',)),
            ('compose', ('service_healthy',)),
        ):
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(out):
                code = entry.main(['tools', 'docker', '--section', section])
            self.assertEqual(code, 0, out.getvalue())
            for token in expected:
                self.assertIn(token, out.getvalue())
        self.assertFalse((self.home / '.docker').exists())
        self.assertFalse(self.data.exists())

    def test_docker_vpn_example_files_are_safe_and_complete(self):
        vpn_file = ROOT / 'examples' / 'docker-vpn' / 'compose.container-via-vpn.yml'
        override_file = ROOT / 'examples' / 'docker-vpn' / 'compose.host-proxy-override.yml'
        vpn_text = vpn_file.read_text(encoding='utf-8')
        self.assertIn('internal: true', vpn_text)
        self.assertIn('condition: service_healthy', vpn_text)
        self.assertIn('read_only: true', vpn_text)
        self.assertIn('cap_drop: [ALL]', vpn_text)
        self.assertIn('PROXY_WORKBENCH_VPN_PASSWORD: ${PROXY_WORKBENCH_VPN_PASSWORD:?set', vpn_text)
        self.assertIn('docker compose -f compose.container-via-vpn.yml down', vpn_text)

        override_text = override_file.read_text(encoding='utf-8')
        self.assertIn('host.docker.internal:host-gateway', override_text)
        self.assertIn('HTTP_PROXY: http://host.docker.internal:', override_text)
        self.assertIn('Undo:', override_text)


if __name__ == '__main__':
    unittest.main()
