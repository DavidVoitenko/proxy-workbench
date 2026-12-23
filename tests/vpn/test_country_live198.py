"""Opt-in desktop export and actual Mihomo delivery on non-forwarding loopback fixtures."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from tests.proxies.own import test_country_export_flow134 as flow
from tests.vpn import test_vpn_preview as preview


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE') and sys.platform == 'darwin',
                     'requires the locally pinned macOS Mihomo archive')
class LiveCountryRoutes(unittest.TestCase):
    setUp = preview.DesktopPreview.setUp  # Includes offline_network and an isolated home.
    record = flow.CountryExportFlow.record

    def _export(self, relays):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        client = preview.DesktopPreview.start(self)
        urls = [f'http://127.0.0.1:{server.server_port}' for server in (relays.first, relays.second)]
        lines = [url.replace('://', '://fixture:upstream-fixture@') for url in urls]
        plan = client.post('/api/personal/preview', json=dict(text='\n'.join(lines)))
        self.assertEqual(plan.status_code, 200)
        saved = client.post('/api/personal/import', json=dict(ticket=plan.json()['ticket'], storage='session'))
        self.assertEqual(saved.status_code, 200)
        rows = {item['proxy']: item for item in saved.json()['items']}
        self.entries = [{key: rows[url][key] for key in ('id', 'revision', 'storage')} for url in urls]
        self.now = time.time()
        self.record(0, 'DE')
        self.record(1, 'NL')
        reply = client.post(preview.URL, json=dict(
            action='country-export', format='clash', selection=self.entries[::-1], confirm=True,
            country_routes=[*flow.ROUTES, dict(domain='own.invalid', country='DIRECT')],
            approved_direct=['own.invalid'], confirm_direct=True,
            include_credentials=True, confirm_credentials=True))
        self.assertEqual(reply.status_code, 200)
        return reply.json()['content'].encode()

    def test_selected_countries_direct_and_unknown(self):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
            import verify_app_routes as lab

        relays = self.enterContext(lab.local_relays(True))
        direct = relays.trap
        direct.tunnel = True  # Serve origin-form GET /fixture without proxy credentials.
        suffix = f':{direct.server_port}'
        profile = self._export(relays)
        directory = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = directory / 'data'
        vpn_distribution.install(data, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, _, _ = vpn_distribution.resolve_pinned(data)
        sandbox = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p']
        env = {key: str(directory) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
        options = dict(env=env, cwd=directory, umask=0o077)
        # Parse the original bytes with no outbound access, then add only local client settings.
        subprocess.run([*sandbox, lab.PROFILE, binary, '-t', '-d', directory, '-f', '-'],
                       input=profile, capture_output=True, check=True, timeout=15, **options)
        runtime = json.loads(profile)
        allowed = ('shop.invalid', 'news.invalid', 'own.invalid')
        denied = ('unknown.invalid', 'sub.own.invalid', 'sub.shop.invalid')
        # All names have the same reachable destination, including those that must be refused.
        names = allowed + denied
        with vpn_core.reserve_ports() as ports:
            runtime.update({'port': ports.mixed_port, 'bind-address': lab.HOST, 'log-level': 'info',
                            'authentication': ['workbench:' + ports.password], 'tun': {'enable': False},
                            'hosts': dict.fromkeys(names, lab.HOST), 'dns': {'enable': False},
                            'geo-auto-update': False})
        command = [*sandbox, lab.PROFILE + relays.sandbox_additions(), binary, '-d', directory, '-f', '-']
        with tempfile.TemporaryFile(dir=directory) as log:
            child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=log, **options)
            try:
                with child.stdin:
                    child.stdin.write(json.dumps(runtime).encode())
                servers = (relays.first, relays.second, direct)
                for name, server in zip(allowed, servers, strict=True):
                    self.assertEqual(lab._macos_request(child, ports, name + suffix), (200, server.marker), name)
                for name in (*denied, lab.HOST):
                    self.assertEqual(lab._macos_request(child, ports, name + suffix)[0], 502, name)
                self.assertFalse(any(server.invalid for server in servers))
                # Refuse the next CONNECT at the first fixture. No fallback may touch the other two.
                relays.first.expected = 'disabled'
                self.assertEqual(lab._macos_request(child, ports, allowed[0] + suffix)[0], 502)
                self.assertTrue(relays.first.invalid)
                self.assertFalse(relays.second.invalid or direct.invalid)
                self.assertEqual([server.seen for server in servers], [1, 1, 1])
                self.assertIsNone(child.poll())
            finally:
                lab._stop(child)
            log.seek(0)
            verdicts = [line for line in log if b'[TCP]' in line]

        tags = ['exit-' + entry.id for entry in relays.exits] + ['DIRECT']
        expected = [f'{name}{suffix} match Domain({name}) using {tag}'
                    for name, tag in zip(allowed, tags, strict=True)]
        expected.extend(f'{name}{suffix} match Match using REJECT' for name in (*denied, lab.HOST))
        for verdict in expected:
            self.assertTrue(any(line.rstrip().endswith(f'--> {verdict}"'.encode()) for line in verdicts), verdict)
