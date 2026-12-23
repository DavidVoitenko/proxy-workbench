"""Approved clients exchanging bytes through an existing Linux Mihomo listener."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.devices import (
    bundle as device_bundle, bundle_linux as device_bundle_linux, bundle_running as running,
)
from proxy_workbench.vpn import core as vpn_core, distribution as dist
from proxy_workbench.vpn.exits import VpnError


_FLAG = '--confirm-running-exchange'
_ARCHIVE = 'PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'
_SING = 'PROXY_WORKBENCH_TEST_SING_BOX'


class ExchangeGuards(unittest.TestCase):
    def test_requires_existing_server_and_isolated_network(self):
        args = device_bundle._parser().parse_args([_FLAG])
        with self.assertRaisesRegex(VpnError, 'running_server_required'):
            device_bundle._server(args, [], {})
        with (patch.object(running, 'sys', Mock(platform='linux')),
              patch.object(socket, 'if_nameindex', return_value=[(1, 'lo'), (2, 'eth0')]),
              patch.object(running, '_bindings', side_effect=AssertionError)):
            with self.assertRaisesRegex(VpnError, 'running_exchange_unsafe'):
                running.probe(42, 'PRIVATE', None, '1.19.35', exchange=True)

    def test_direct_mode_must_be_live_and_match_listener(self):
        transport = Mock()
        doc = {'mode': 'direct', 'mixed-port': 7890, 'allow-lan': False}
        for change in ({'mode': 'rule'}, {'mode': 'global'}, {'allow-lan': True}, {'mixed-port': 7891}):
            transport._call.return_value = json.dumps({**doc, **change}).encode()
            with self.assertRaisesRegex(VpnError, 'running_exchange_unsafe'):
                running._require_direct(transport, 7890)
        transport._call.assert_called_with('GET', '/configs', expect=200)

    def test_manifest_cannot_downgrade_to_snapshot(self):
        for source in ('snapshot', 'installed_core'):
            raw = json.dumps({'schema': 'device-bundle-check/1', 'server_sha256': 'a' * 64,
                              'server_source': source, 'running_exchange_required': True,
                              'profiles': {'clash': {'installed': '1.19.35', 'sha256': 'a' * 64}}}).encode()
            with self.assertRaisesRegex(VpnError, 'invalid_manifest'):
                device_bundle._approved_profiles(raw, hashlib.sha256(raw).hexdigest())


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get(_ARCHIVE) and os.environ.get(_SING)
                     and socket.if_nameindex() == [(1, 'lo')], 'isolated Linux with both local cores')
class RunningExchange(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = self.home / 'PRIVATE-input'
        source.write_text('socks5://private-host.invalid:1080\n')
        source.chmod(0o600)
        self.bundle = self.home / 'bundle'
        data = self.home / 'data'
        dist.install(data, archive=Path(os.environ[_ARCHIVE]))
        self.binary, digest, tag = dist.resolve_pinned(data)
        target = 'sing-box@' + os.environ[_SING + '_VERSION']
        self.args = ['--server-data', str(data), '--server-minimum', 'mihomo', tag[1:],
                     '--minimum-client', 'clash', tag[1:], '--check-client', 'clash', str(self.binary), digest,
                     '--server-minimum', 'sing-box', '1.11.0', '--minimum-client', target, '1.11.0',
                     '--check-client', target, os.environ[_SING], os.environ[_SING + '_SHA256'],
                     '--confirm-owner', '--confirm-client-check']
        self.export = ['--input', str(source), '--input-format', 'links', '--client', 'clash', '--client', target,
                       '--output', str(self.bundle), '--with-manifest']

    def start(self, mode='direct', **extra):
        config = self.home / 'PRIVATE.json'
        with vpn_core.reserve_ports() as ports:
            doc = {'mixed-port': ports.mixed_port, 'external-controller': f'127.0.0.1:{ports.control_port}',
                   'secret': ports.secret, 'bind-address': '127.0.0.1', 'allow-lan': False,
                   'geo-auto-update': False, 'mode': mode, 'rules': ['MATCH,REJECT'], **extra}
            config.write_text(json.dumps(doc))
            config.chmod(0o600)
        self.secret = ports.secret.encode()
        child = subprocess.Popen([self.binary, '-d', self.home, '-f', config], cwd=self.home,
                                 env={'HOME': str(self.home)}, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(child.wait, timeout=5)
        self.addCleanup(child.terminate)
        deadline = time.monotonic() + 8
        while not all(device_bundle_linux._owns(child.pid, p) for p in (ports.mixed_port, ports.control_port)):
            self.assertIsNone(child.poll())
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.02)
        self.args.extend(['--running-server', str(child.pid), str(config)])
        self.child = child
        return config

    def cli(self, *extra, error=None):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'device-bundle', *self.args, *extra],
                                capture_output=True, timeout=60)
        self.assertIsNone(self.child.poll())
        for marker in (b'PRIVATE', b'private-host', self.secret, str(self.home).encode()):
            self.assertNotIn(marker, result.stdout + result.stderr)
        self.assertEqual(result.returncode, 2 if error else 0, result.stdout)
        if '--table' in extra:
            return result.stdout.decode()
        doc = json.loads(result.stdout)
        if error:
            self.assertEqual(doc, {'ok': False, 'code': error})
        elif doc.get('code') != 'running_exchange_incomplete':
            self.assertEqual(doc['server_source'], 'running_core')
            self.assertEqual([x['client_check']['running_exchange'] for x in doc['clients']], ['passed'] * 2)
        return doc

    def test_export_recheck_and_reissue_require_both_clients(self):
        config = self.start()
        original = config.read_bytes()
        plan = self.cli(*self.export, _FLAG)
        self.assertFalse(self.bundle.exists())
        self.assertTrue(self.cli(*self.export, _FLAG, '--confirm', plan['confirmation'])['written'])
        check = ['--recheck', str(self.bundle), '--manifest-sha256', plan['manifest_sha256']]
        self.cli(*check, error='running_exchange_confirmation_required')
        self.assertIn('Running HTTP CONNECT', self.cli(*check, _FLAG, '--table'))
        new = self.home / 'new'
        reissue = [*check, '--reissue', str(new), _FLAG]
        preview = self.cli(*reissue)
        self.assertTrue(self.cli(*reissue, '--confirm', preview['confirmation'])['written'])
        for bundle in (self.bundle, new):
            self.assertIs(json.loads((bundle / 'bundle.json').read_bytes())['running_exchange_required'], True)
            for path in bundle.iterdir():
                self.assertNotIn(self.secret, path.read_bytes())
        self.assertEqual(config.read_bytes(), original)

    def test_local_file_cannot_authorize_live_rule_mode(self):
        config = self.start(mode='rule')
        config.write_text(json.dumps({**json.loads(config.read_bytes()), 'mode': 'direct'}))
        self.cli(*self.export, _FLAG, error='running_exchange_unsafe')
        self.assertFalse(self.bundle.exists())

    def test_existing_server_requires_login_no_synthetic_fallback(self):
        self.start(authentication=['workbench:PRIVATE'])
        preview = self.cli(*self.export, _FLAG)
        self.assertEqual(preview['code'], 'running_exchange_incomplete')
        self.assertIsNone(preview['confirmation'])
        for row in preview['clients']:
            self.assertFalse(row['ready'])
            self.assertEqual(row['client_check']['compatibility'], 'unverified')
            self.assertIn(row['client_check']['running_exchange'], ('running_exchange_failed', 'running_exchange_timeout'))
        self.assertFalse(self.bundle.exists())
