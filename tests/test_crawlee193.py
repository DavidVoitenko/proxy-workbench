"""Ordered Desktop listener selection with real loopback TCP, TLS and Crawlee sessions."""
import asyncio
import json
import shutil
import socket
import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests import test_crawlee182 as desktop


class TieredSessions(desktop.DesktopRoutes):
    def setUp(self):
        super().setUp()
        # Reserve the port while starting the fixtures. On macOS a bound socket can time out.
        reserved = self.enterContext(socket.socket())
        reserved.bind(('127.0.0.1', 0))
        self.dead = self.tier(reserved.getsockname()[1], 'b')
        self.live = {'api_port': self.desktop.server_port, 'api_token': desktop.TOKEN, 'access_id': desktop.ACCESS,
                     'port': self.server.server_port}
        self.spare = self.serve(desktop.sdk.Listener)
        self.spare.tls = self.server.tls
        self.spare.checks, self.spare.tunnels, self.spare.requests = [], [], []
        self.backup = self.tier(self.spare.server_port, 'c')
        reserved.close()
        self.selections = []
        # First session on tier two, then independent sessions on tier one.
        self.enterContext(patch.object(desktop.sdk, 'CODES', (204, 200, 403, 429, 204)))
        self.observations = ['ok'] * 10 + ['revoked', 'ok']

        def readiness(handler):
            if len(handler.server.checks) < 5:
                return desktop.ready(handler)
            handler.server.checks.append((handler.path, handler.headers))
            handler.send_response(407)
            handler.end_headers()

        self.enterContext(patch.object(desktop.sdk.Listener, 'do_GET', readiness))

    def serve(self, handler):
        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), handler))
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def tier(self, port, letter):
        server = self.serve(desktop.gui.Handler)
        access = 'acc_' + letter * 24

        def personal(action, body):
            self.assertEqual((action, body), ('listener-status', {}))
            return {'listener': {'id': access, 'url': f'http://127.0.0.1:{port}', 'device_metered': True}}

        server.app = SimpleNamespace(token=letter * 43, port=port, personal=SimpleNamespace(handle=personal))
        return {'api_port': server.server_port, 'api_token': server.app.token, 'access_id': access, 'port': port}

    def select(self, app, *, allow_public):
        self.selections.append(app.port if app is not self.desktop.app else self.server.server_port)
        if app is self.desktop.app:
            return super().select(app, allow_public=allow_public)
        self.assertFalse(allow_public)
        policy = desktop.route_policy.Policy({'schema': 1, 'rules': [{'match': 'site.test', 'action': 'allow'}]})
        return SimpleNamespace(personal=True, port=app.port, _guard=SimpleNamespace(destination_policy=policy),
                               _service=SimpleNamespace(_phone_paused=False), probe=lambda p: self.assertEqual(p, app.port))

    def assert_exchange(self):
        self.assertEqual(self.observations, [])
        # Failed discovery and blocked requests never consult the next Desktop.
        self.assertEqual(self.selections, [self.dead['port']] * 4 + [self.live['port']] * 12)
        self.assertFalse(self.spare.checks or self.spare.tunnels or self.spare.requests)
        for records, path, count in ((self.server.checks, '/status', 6), (self.server.tunnels, 'site.test:443', 5),
                                     (self.server.requests, '/health', 5)):
            self.assertEqual([p for p, _ in records], [path] * count)
            for _, headers in records:
                for tier in (self.dead, self.live, self.backup):
                    self.assertNotIn(tier['api_token'], str(headers))
                    self.assertNotIn(tier['access_id'], str(headers))

    def test_python(self):
        from crawlee.sessions import SessionPool

        from integrations.crawlee.monitor import tiered_desktop_session

        def session(*tiers):
            return tiered_desktop_session(tiers=tiers, owner_host='site.test', max_checks=2)

        sessions = []
        lookup = SessionPool.get_session_by_id

        async def record(pool, session_id):
            instance = await lookup(pool, session_id)
            sessions.append(instance)
            return instance

        async def run():
            dead, live, backup = self.dead, self.live, self.backup
            for tiers, message in (
                    ([], '1 to 3'), ([dead, dict(live, api_port=dead['port'])], 'distinct'),
                    ([dict(dead, api_token='x' * 43), live], 'Desktop API unavailable'),
                    ([dict(dead, access_id=live['access_id']), live], 'Personal route unavailable'),
                    ([dict(dead, port=backup['port']), live], 'Gateway changed'),
                    ([dead], 'No approved listener')):
                with self.assertRaisesRegex((ValueError, RuntimeError), message):
                    async with session(*tiers):
                        self.fail('unexpected session')
            async with session(dead, live, backup) as (check, tier):
                self.assertEqual(tier, 2)
                self.assertEqual(await check(), 204)
                self.assertEqual(await check(), 200)
                with self.assertRaisesRegex(RuntimeError, 'closed'):
                    await check()
            for code in (403, 429):
                async with session(live, backup) as (check, tier):
                    self.assertEqual(tier, 1)
                    self.assertEqual(await check(), code)
                    with self.assertRaisesRegex(RuntimeError, 'closed'):
                        await check()
            async with session(live, backup) as (check, tier):
                self.assertEqual(await check(), 204)
                with self.assertRaisesRegex(RuntimeError, 'Personal route unavailable'):
                    await check()
                with self.assertRaisesRegex(RuntimeError, 'closed'):
                    await check()
            with self.assertLogs('crawlee', level='ERROR') as logs:
                async with session(live, backup) as (check, tier):
                    with self.assertRaisesRegex(RuntimeError, 'Health check unavailable'):
                        await check()
                    with self.assertRaisesRegex(RuntimeError, 'closed'):
                        await check()
            for item in (dead, live, backup):
                self.assertNotIn(item['api_token'], str(logs.output))
            self.assertEqual(len(sessions), 6)
            self.assertIs(sessions[0], sessions[1])
            self.assertEqual(len({id(item) for item in sessions}), 5)

        with patch('certifi.where', return_value=str(self.ca)), patch.object(SessionPool, 'get_session_by_id', record):
            asyncio.run(run())
        self.assert_exchange()

    def test_javascript(self):
        tiers = [{'apiPort': t['api_port'], 'apiToken': t['api_token'], 'accessId': t['access_id'], 'port': t['port']}
                 for t in (self.dead, self.live, self.backup)]
        script = 'const [dead, live, backup] = ' + json.dumps(tiers) + ';\n' + """
import assert from 'node:assert/strict';
import net from 'node:net';
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0];
    assert.equal(options.host, '127.0.0.1');
    assert.ok([dead, live, backup].some(t => [t.apiPort, t.port].includes(Number(options.port))));
    return connect.apply(this, args);
};
const { withTieredDesktopSession } = await import('./monitor.mjs');
const { SessionPool } = await import('@crawlee/basic');
const lookup = SessionPool.prototype.getSession;
const sessions = [];
SessionPool.prototype.getSession = async function (id) {
    const instance = await lookup.call(this, id);
    sessions.push(instance);
    return instance;
};
const session = (tiers, use) => withTieredDesktopSession({tiers, ownerHost: 'site.test', maxChecks: 2}, use);
for (const [tiers, message] of [
    [[], /1 to 3/], [[dead, {...live, apiPort: dead.port}], /distinct/],
    [[{...dead, apiToken: 'x'.repeat(43)}, live], /Desktop API unavailable/],
    [[{...dead, accessId: live.accessId}, live], /Personal route unavailable/],
    [[{...dead, port: backup.port}, live], /Gateway changed/],
    [[dead], /No approved listener/],
]) await assert.rejects(session(tiers, () => assert.fail('unexpected session')), message);
await session([dead, live, backup], async (check, tier) => {
    assert.equal(tier, 2);
    assert.equal(await check(), 204);
    assert.equal(await check(), 200);
    await assert.rejects(check(), /closed/);
});
for (const code of [403, 429]) {
    await session([live, backup], async (check, tier) => {
        assert.equal(tier, 1);
        assert.equal(await check(), code);
        await assert.rejects(check(), /closed/);
    });
}
await session([live, backup], async check => {
    assert.equal(await check(), 204);
    await assert.rejects(check(), /Personal route unavailable/);
    await assert.rejects(check(), /closed/);
});
await session([live, backup], async check => {
    await assert.rejects(check(), /Health check unavailable/);
    await assert.rejects(check(), /closed/);
});
assert.equal(sessions.length, 6);
assert.equal(sessions[0], sessions[1]);
assert.equal(new Set(sessions).size, 5);
"""
        env = {'NO_PROXY': '*', 'NODE_EXTRA_CA_CERTS': str(self.ca), 'HOME': str(self.ca.parent)}
        result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-'], input=script,
                                cwd=Path(__file__).resolve().parents[1] / 'integrations/crawlee', env=env, text=True,
                                capture_output=True, check=False, timeout=30)
        for tier in tiers:
            self.assertNotIn(tier['apiToken'], result.stderr + result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_exchange()
