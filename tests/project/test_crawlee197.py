"""Install both local adapters and consume their public APIs outside the source tree."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.gateway import test_crawlee182 as desktop


SOURCE = Path(__file__).resolve().parents[2] / 'integrations/crawlee'


def install_python(home):
    # pip builds in place. Keep build metadata and the installed wheel in the fixture.
    source = home / 'source'
    source.mkdir()
    for name in ('pyproject.toml', '__init__.py', 'monitor.py'):
        shutil.copyfile(SOURCE / name, source / name)
    target = home / 'installed'
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--no-index', '--no-deps', '--no-build-isolation',
                    '--disable-pip-version-check', '--no-cache-dir', '--target', str(target), str(source)],
                   cwd=home, stdout=subprocess.DEVNULL, check=True, timeout=30)
    return target


def install_js(home):
    app = home / 'app'
    app.mkdir()
    (app / 'package.json').write_text('{"private":true}', encoding='utf-8')
    subprocess.run([shutil.which('npm') or 'npm', 'install', '--offline', '--ignore-scripts', '--no-audit',
                    '--no-fund', '--no-package-lock', '--legacy-peer-deps', '--install-links', str(SOURCE)],
                   cwd=app, env=dict(os.environ, npm_config_cache=str(home / 'cache')),
                   stdout=subprocess.DEVNULL, check=True, timeout=30)
    return app


class LocalPackages(unittest.TestCase):
    @unittest.skipUnless(all(importlib.util.find_spec(name) for name in ('pip', 'setuptools', 'wheel')),
                         'Python build tools unavailable')
    def test_wheel(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = install_python(Path(tmp))
            package = target / 'proxy_workbench_crawlee'
            self.assertEqual({p.name for p in package.glob('*.py')}, {'__init__.py', 'monitor.py'})
            self.assertFalse(list(package.glob('*.mjs')))
            metadata, = target.glob('*.dist-info/METADATA')
            text = metadata.read_text(encoding='utf-8')
            self.assertIn('Requires-Dist: crawlee==1.11.7', text)
            self.assertIn('Requires-Dist: proxy-workbench', text)

    @unittest.skipUnless(shutil.which('npm'), 'npm unavailable')
    def test_npm(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = install_js(Path(tmp)) / 'node_modules/proxy-workbench-crawlee'
            self.assertFalse(package.is_symlink())
            self.assertEqual({p.name for p in package.iterdir()}, {'package.json', 'index.mjs', 'monitor.mjs', 'README.md'})
            metadata = json.loads((package / 'package.json').read_text(encoding='utf-8'))
            self.assertEqual(metadata['peerDependencies'], {'@crawlee/basic': '4.0.1'})
            self.assertTrue(metadata['private'])


class InstalledSessions(desktop.DesktopRoutes):
    def setUp(self):
        super().setUp()
        # Wrong host, wrong port, one check, two checks ending in a refusal,
        # then one good check and a changed access before the next request.
        self.observations = ['ok'] * 10 + ['account']
        self.enterContext(patch.object(desktop.sdk, 'CODES', (204, 200, 429, 204)))

    def assert_exchange(self):
        self.assertEqual(self.observations, [])
        self.assertEqual([p for p, _ in self.server.checks], ['/status'] * 4)
        self.assertEqual([p for p, _ in self.server.tunnels], ['site.test:443'] * 4)
        self.assertEqual([p for p, _ in self.server.requests], ['/health'] * 4)
        for _, headers in self.server.checks + self.server.tunnels + self.server.requests:
            self.assertNotIn(desktop.TOKEN, str(headers))
            self.assertNotIn(desktop.ACCESS, str(headers))

    def test_python(self):
        target = install_python(self.ca.parent)
        with patch.object(sys, 'path', [str(target), *sys.path]), patch.dict(sys.modules):
            import proxy_workbench_crawlee as adapter
            self.assertTrue(Path(adapter.__file__).is_relative_to(target))
            selected = dict(api_port=self.desktop.server_port, api_token=desktop.TOKEN, access_id=desktop.ACCESS,
                            port=self.server.server_port)
            options = dict(selected, owner_host='site.test')

            async def run():
                with self.assertRaises(ValueError):
                    await adapter.monitor_from_desktop(**dict(options, port=None))
                with self.assertRaisesRegex(RuntimeError, 'Personal route unavailable'):
                    await adapter.monitor_from_desktop(**selected, owner_host='other.test')
                with self.assertRaisesRegex(RuntimeError, 'Gateway changed'):
                    await adapter.monitor_from_desktop(**dict(options, port=self.wrong_port()))
                self.assertEqual(await adapter.monitor_from_desktop(**options), 204)
                async with adapter.desktop_session(**options, max_checks=3) as check:
                    self.assertEqual(await check(), 200)
                    self.assertEqual(await check(), 429)
                    with self.assertRaisesRegex(RuntimeError, 'closed'):
                        await check()
                async with adapter.tiered_desktop_session(tiers=[selected], owner_host='site.test',
                                                          max_checks=3) as (check, tier):
                    self.assertEqual(tier, 1)
                    self.assertEqual(await check(), 204)
                    with self.assertRaisesRegex(RuntimeError, 'Personal route unavailable'):
                        await check()
                    with self.assertRaisesRegex(RuntimeError, 'closed'):
                        await check()

            with patch('certifi.where', return_value=str(self.ca)):
                asyncio.run(run())
        self.assert_exchange()

    def wrong_port(self):
        used = (self.server.server_port, self.desktop.server_port)
        return next(port for port in (1234, 1235, 1236) if port not in used)

    def test_javascript(self):
        app = install_js(self.ca.parent)
        # Reuse the preinstalled SDK as a peer, with no registry or npm cache.
        (self.ca.parent / 'node_modules').symlink_to(SOURCE / 'node_modules', target_is_directory=True)
        selected = dict(apiPort=self.desktop.server_port, apiToken=desktop.TOKEN, accessId=desktop.ACCESS,
                        port=self.server.server_port)
        script = 'const selected = ' + json.dumps(selected) + '; const wrong = ' + str(self.wrong_port()) + ';\n' + """
import assert from 'node:assert/strict';
import net from 'node:net';
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0];
    assert.equal(options.host, '127.0.0.1');
    assert.ok([selected.apiPort, selected.port].includes(Number(options.port)));
    return connect.apply(this, args);
};
const { monitorFromDesktop, withDesktopSession, withTieredDesktopSession } = await import('proxy-workbench-crawlee');
const options = { ...selected, ownerHost: 'site.test' };
await assert.rejects(monitorFromDesktop({...options, port: undefined}), /distinct/);
await assert.rejects(monitorFromDesktop({...options, ownerHost: 'other.test'}), /Personal route unavailable/);
await assert.rejects(monitorFromDesktop({...options, port: wrong}), /Gateway changed/);
assert.equal(await monitorFromDesktop(options), 204);
await withDesktopSession({...options, maxChecks: 3}, async check => {
    assert.equal(await check(), 200);
    assert.equal(await check(), 429);
    await assert.rejects(check(), /closed/);
});
await withTieredDesktopSession({tiers: [selected], ownerHost: 'site.test', maxChecks: 3}, async (check, tier) => {
    assert.equal(tier, 1);
    assert.equal(await check(), 204);
    await assert.rejects(check(), /Personal route unavailable/);
    await assert.rejects(check(), /closed/);
});
"""
        result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-'], input=script, cwd=app,
                                env={'NO_PROXY': '*', 'NODE_EXTRA_CA_CERTS': str(self.ca), 'HOME': str(self.ca.parent)},
                                text=True, capture_output=True, timeout=30)
        self.assertNotIn(desktop.TOKEN, result.stderr + result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_exchange()
