"""Bound Crawlee sessions with synthetic Desktop state and loopback TLS."""
import asyncio
import json
from pathlib import Path
import shutil
import subprocess
from unittest.mock import patch

from tests.gateway import test_crawlee182 as desktop


CHANGES = ('account', 'port', 'revoked', 'extra-host', 'exhausted', 'missing-budget', 'provider')
CODES = (204, 200, 302, 403, 429) + (204,) * len(CHANGES)


class PinnedSession(desktop.DesktopRoutes):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(desktop.sdk, 'CODES', CODES))
        self.observations = ['ok', 'ok'] * 5
        for change in CHANGES:
            # One successful HEAD, then a change between readiness and CONNECT.
            self.observations.extend(('ok', 'ok', 'ok', change))
        self.observations.append('ok')  # Scope exits without a call.

    def personal(self, action, body):
        result = super().personal(action, body)
        listener = result['listener']
        if self.state != 'missing-budget':
            remaining = 0 if self.state == 'exhausted' else 10000 - len(self.server.requests)
            listener['device_budget'] = dict(limit_bytes=10000, remaining_bytes=remaining, exhausted=not remaining)
        listener['provider_budget'] = dict(limit_bytes=20000, remaining_bytes=0 if self.state == 'provider' else 15000,
                                           exhausted=False)
        return result

    def assert_exchange(self):
        self.assertEqual(self.observations, [])
        for records, path, count in ((self.server.checks, '/status', len(CODES) + len(CHANGES)),
                                     (self.server.tunnels, 'site.test:443', len(CODES)),
                                     (self.server.requests, '/health', len(CODES))):
            self.assertEqual([p for p, _ in records], [path] * count)
            for _, headers in records:
                self.assertNotIn(desktop.TOKEN, str(headers))
                self.assertNotIn(desktop.ACCESS, str(headers))
                for name in ('Authorization', 'Proxy-Authorization', 'X-Workbench-Token'):
                    self.assertNotIn(name, headers)

    def test_python(self):
        from crawlee.sessions import SessionPool
        from integrations.crawlee.monitor import desktop_session

        inputs = dict(api_port=self.desktop.server_port, api_token=desktop.TOKEN, access_id=desktop.ACCESS,
                      owner_host='site.test')
        sessions = []
        lookup = SessionPool.get_session_by_id

        async def record(pool, session_id):
            session = await lookup(pool, session_id)
            sessions.append(session)
            return session

        async def run():
            for limit in (False, 0, 51, 1.5):
                with self.assertRaises(ValueError):
                    async with desktop_session(**inputs, max_checks=limit):
                        self.fail('accepted invalid limit')
            async with desktop_session(**inputs, max_checks=2) as check:
                first = asyncio.create_task(check())
                await asyncio.sleep(0)
                with self.assertRaisesRegex(RuntimeError, 'busy'):
                    await check()
                self.assertEqual(await first, 204)
                self.assertEqual(await check(), 200)
                with self.assertRaisesRegex(RuntimeError, 'closed'):
                    await check()
            self.assertEqual(len(sessions), 2)
            self.assertIsNotNone(sessions[0])
            self.assertIs(sessions[0], sessions[1])
            for code in (302, 403, 429):
                async with desktop_session(**inputs, max_checks=2) as check:
                    self.assertEqual(await check(), code)
                    with self.assertRaisesRegex(RuntimeError, 'closed'):
                        await check()
            with self.assertLogs('crawlee', level='ERROR') as logs:
                for change in CHANGES:
                    with self.subTest(change=change):
                        async with desktop_session(**inputs, max_checks=3) as check:
                            self.assertEqual(await check(), 204)
                            with self.assertRaisesRegex(RuntimeError, 'Health check unavailable'):
                                await check()
                            with self.assertRaisesRegex(RuntimeError, 'closed'):
                                await check()
            self.assertNotIn(desktop.TOKEN, str(logs.output))
            async with desktop_session(**inputs, max_checks=2) as check:
                pass
            with self.assertRaisesRegex(RuntimeError, 'closed'):
                await check()

        with patch('certifi.where', return_value=str(self.ca)), patch.object(SessionPool, 'get_session_by_id', record):
            asyncio.run(run())
        self.assert_exchange()

    def test_javascript(self):
        inputs = dict(apiPort=self.desktop.server_port, apiToken=desktop.TOKEN, accessId=desktop.ACCESS,
                      ownerHost='site.test', maxChecks=2)
        script = 'const input = ' + json.dumps(inputs) + ';\nconst changes = ' + json.dumps(CHANGES) + ';\n' + """
import assert from 'node:assert/strict';
import net from 'node:net';
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0];
    assert.equal(options.host, '127.0.0.1');
    assert.ok([input.apiPort, Number(process.env.PRIVATE_PORT)].includes(Number(options.port)));
    return connect.apply(this, args);
};
const { withDesktopSession } = await import('./monitor.mjs');
const { SessionPool } = await import('@crawlee/basic');
const lookup = SessionPool.prototype.getSession;
const sessions = [];
SessionPool.prototype.getSession = async function (id) {
    assert.ok(id);
    const session = await lookup.call(this, id);
    sessions.push(session);
    return session;
};
for (const maxChecks of [false, 0, 51, 1.5]) {
    await assert.rejects(withDesktopSession({...input, maxChecks}, () => {}), /1 to 50/);
}
await withDesktopSession(input, async check => {
    const first = check();
    await assert.rejects(check(), /busy/);
    assert.equal(await first, 204);
    assert.equal(await check(), 200);
    await assert.rejects(check(), /closed/);
});
assert.equal(sessions.length, 2);
assert.ok(sessions[0]);
assert.equal(sessions[0], sessions[1]);
for (const code of [302, 403, 429]) {
    await withDesktopSession(input, async check => {
        assert.equal(await check(), code);
        await assert.rejects(check(), /closed/);
    });
}
for (const change of changes) {
    await withDesktopSession({...input, maxChecks: 3}, async check => {
        assert.equal(await check(), 204, change);
        await assert.rejects(check(), /Health check unavailable/);
        await assert.rejects(check(), /closed/);
    });
}
const retained = await withDesktopSession(input, check => check);
await assert.rejects(retained(), /closed/);
"""
        env = {'NO_PROXY': '*', 'NODE_EXTRA_CA_CERTS': str(self.ca), 'PRIVATE_PORT': str(self.server.server_port),
               'HOME': str(self.ca.parent)}
        result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-'], input=script,
                                cwd=Path(__file__).resolve().parents[2] / 'integrations/crawlee', env=env, text=True,
                                capture_output=True, timeout=45)
        self.assertNotIn(desktop.TOKEN, result.stderr + result.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_exchange()
