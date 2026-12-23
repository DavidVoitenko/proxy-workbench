"""Authenticated local process check through device-bundle's ordinary CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.devices import (
    bundle as device_bundle, bundle_check as device_bundle_check, bundle_linux as device_bundle_linux,
    bundle_running as running,
)
from proxy_workbench.vpn import core as vpn_core, distribution as dist
from proxy_workbench.vpn.exits import VpnError
from tests.vpn import test_server_compat170 as fixture


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class RunningGuards(unittest.TestCase):
    setUp = fixture.ServerSnapshot.setUp
    pin = fixture.ServerSnapshot.pin
    release = fixture.ServerSnapshot.release
    install = fixture.ServerSnapshot.install
    install_release = fixture.ServerSnapshot.install_release
    cli = fixture.ServerSnapshot.cli

    def test_require_one_pid_and_local_installation(self):
        flag = ['--running-server', '42', 'PRIVATE']
        with patch.object(subprocess, 'Popen', side_effect=AssertionError):
            for bad in (flag * 2, ['--running-server', '0', 'PRIVATE'], ['--running-server', '../42', 'PRIVATE']):
                self.assertEqual(self.cli(*self.clients, *self.server, *bad, error=True)['code'],
                                 'invalid_running_server')
            with patch.object(device_bundle, 'sys', Mock(platform='linux')):
                self.assertEqual(self.cli(*self.clients, *flag, error=True)['code'], 'server_probe_required')
            with patch.object(device_bundle, 'sys', Mock(platform='darwin')):
                self.assertEqual(self.cli(*self.clients, *self.server, *flag, error=True)['code'],
                                 'running_server_unavailable')

    def test_read_only_private_loopback_settings(self):
        path = self.home / 'PRIVATE.json'
        good = {'mixed-port': 7890, 'external-controller': '127.0.0.1:9090', 'secret': 'x' * 43}
        for change in ({'external-controller': '192.0.2.1:9090'}, {'external-controller': 'localhost:9090'},
                       {'mixed-port': 9090}, {'mixed-port': True}, {'secret': 'short'}, {'secret': 'x' * 42 + '\n'},
                       {}):
            path.write_text(json.dumps({**good, **change}))
            path.chmod(0o600 if change else 0o644)
            with self.assertRaisesRegex(VpnError, 'invalid_running_config'):
                running._bindings(path)

    def test_process_change_invalidates_confirmation_and_cleans_stage(self):
        args = [*self.clients, *self.server, '--running-server', '42', 'PRIVATE', '--with-manifest']
        a = running.Running(42, self.home / 'PRIVATE', b'a' * 32)
        b = running.Running(42, a.config, b'b' * 32)
        with patch.object(device_bundle, 'sys', Mock(platform='linux')), patch.object(running, 'probe') as probe:
            probe.return_value = a
            confirm = self.cli(*args)['confirmation']
            probe.return_value = b
            self.assertEqual(self.cli(*args, '--confirm', confirm, error=True)['code'], 'plan_changed')
            probe.side_effect = [a, b]
            self.assertEqual(self.cli(*args, '--confirm', confirm, error=True)['code'], 'plan_changed')
            self.assertFalse(self.output.exists())
            self.assertFalse(list(self.home.glob('.pwb-device-*')))


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')
                     and os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX'), 'requires both local Linux cores')
class RunningMihomo(unittest.TestCase):
    def test_preview_write_recheck_and_refuse_wrong_process_or_secret(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = home / 'PRIVATE-input'
        source.write_text('http://private-host.invalid:8080\n')
        source.chmod(0o600)
        data, config, bundle = home / 'data', home / 'PRIVATE.json', home / 'bundle'
        dist.install(data, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, digest, tag = dist.resolve_pinned(data)
        with vpn_core.reserve_ports() as ports:
            doc = {'mixed-port': ports.mixed_port, 'external-controller': f'127.0.0.1:{ports.control_port}',
                   'secret': ports.secret, 'bind-address': '127.0.0.1', 'allow-lan': False,
                   'geo-auto-update': False, 'mode': 'rule', 'rules': ['MATCH,REJECT']}
            config.write_text(json.dumps(doc))
            config.chmod(0o600)
        child = subprocess.Popen([binary, '-d', home, '-f', config], cwd=home, env={'HOME': str(home)},
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(child.wait, timeout=5)
        self.addCleanup(child.terminate)
        deadline = time.monotonic() + 8
        while not all(device_bundle_linux._owns(child.pid, p) for p in (ports.mixed_port, ports.control_port)):
            self.assertIsNone(child.poll())
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.02)

        sing = 'PROXY_WORKBENCH_TEST_SING_BOX'
        target = 'sing-box@' + os.environ[sing + '_VERSION']
        args = ['--server-data', str(data), '--server-minimum', 'mihomo', tag[1:],
                '--server-minimum', 'sing-box', '1.11.0', '--check-client', 'clash', str(binary), digest,
                '--check-client', target, os.environ[sing], os.environ[sing + '_SHA256'],
                '--minimum-client', 'clash', tag[1:], '--minimum-client', target, '1.11.0',
                '--confirm-owner', '--confirm-client-check']
        live = ['--running-server', str(child.pid), str(config)]
        export = ['--input', str(source), '--input-format', 'links', '--client', 'clash', '--client', target,
                  '--output', str(bundle), '--with-manifest']

        def cli(*extra, error=None):
            result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'device-bundle', *args, *extra],
                                    capture_output=True, timeout=60)
            for marker in (b'PRIVATE', b'private-host', ports.secret.encode(), str(home).encode()):
                self.assertNotIn(marker, result.stdout + result.stderr)
            self.assertEqual(result.returncode, 2 if error else 0, result.stdout)
            report = json.loads(result.stdout)
            if error:
                self.assertEqual(report, {'ok': False, 'code': error})
            else:
                self.assertEqual(report['server_source'], 'running_core')
                self.assertEqual(report['server_version'], tag[1:])
                self.assertEqual([x['client_check']['status'] for x in report['clients']], ['passed', 'passed'])
            return report

        with self.assertRaisesRegex(VpnError, 'server_version_mismatch'):
            running.probe(child.pid, config, device_bundle_check.Pin(str(binary), digest), '0.0.1')
        cli(*export, '--running-server', str(os.getpid()), str(config), error='running_server_unverified')
        wrong = home / 'PRIVATE-wrong'
        wrong.write_text(json.dumps({**doc, 'secret': 'x' * 43}))
        wrong.chmod(0o600)
        cli(*export, *live[:-1], str(wrong), error='running_server_auth_failed')
        preview = cli(*export, *live)
        self.assertFalse(bundle.exists())
        self.assertTrue(cli(*export, *live, '--confirm', preview['confirmation'])['written'])
        self.assertEqual(json.loads((bundle / 'bundle.json').read_bytes())['server_source'], 'running_core')
        for path in bundle.iterdir():
            self.assertNotIn(ports.secret.encode(), path.read_bytes())
        recheck = ['--recheck', str(bundle), '--manifest-sha256', preview['manifest_sha256']]
        cli(*recheck, error='running_server_required')
        self.assertEqual(cli(*recheck, *live)['previous_server_source'], 'running_core')
        reissued = home / 'reissued'
        reissue = [*recheck, '--reissue', str(reissued)]
        cli(*reissue, error='running_server_required')
        preview = cli(*reissue, *live)
        self.assertTrue(cli(*reissue, *live, '--confirm', preview['confirmation'])['written'])
        self.assertEqual(json.loads((reissued / 'bundle.json').read_bytes())['server_source'], 'running_core')
        self.assertIsNone(child.poll())
