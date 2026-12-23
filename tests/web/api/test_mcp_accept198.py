"""MCP stdio → scoped API → durable worker → loopback CONNECT + TLS → private results."""
import asyncio
import importlib.util
import json
import os
import ssl
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api
from proxy_workbench.base.storage import db
from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.integrations.mcp import budget as mcp_budget, status as mcp_status
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.integrations.mcp import test_mcp_status as support
from tests.support.workbench_support import add_candidate, store_profile


class AgentSearch(unittest.TestCase):
    start = support.MonitorTest.start
    _serve = tls.ExitSampleTLSTests._serve
    permissions = ('jobs.submit', 'jobs.read', 'read.results', 'read.results.detail')

    def setUp(self):
        tls.ExitSampleTLSTests.setUp(self)
        self.enterContext(patch.object(proxytool, 'TLS', ssl.create_default_context(cafile=str(self.ca))))
        self.wb = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.wb.conn
        self.group = db.create_collection(self.conn, 'Owned', collection_id='approved-collection')
        self.profile = 'approved-profile'
        config = proxytool.validate_targets([dict(url=tls.ECHO_URL, contains='ok')],
                                           SimpleNamespace(attempts=1, timeout=3, max_bytes=1024))
        config['confirm_passed'] = True
        store_profile(self.conn, self.profile, config, revision=1)
        self.conn.commit()
        self.policy = self.home / 'mcp-robots.json'
        self.rules = dict(collection_id=self.group, profile_id=self.profile, profile_revision=1,
                          origins={'https://echo.example.test': 'User-agent: *\nAllow: /ip$'})
        self.approve()
        self.manager = api.key_manager(self.home)
        self.addCleanup(self.manager.conn.close)
        self.token = self.issue(self.permissions)
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=self.token))
        self.budget = self.home / 'agent.sqlite3'
        self.export = self.home / 'report.json'
        mcp_budget.initialize(self.budget, 120, 12_000_000)

    def issue(self, rights, collection=None):
        return self.manager.bootstrap_admin(local_trusted=True, name='fixture', permissions=rights,
                                            scope={'collections': [collection or self.group]}).secret

    def approve(self):
        self.policy.write_text(json.dumps(self.rules))

    def member(self, country='DE', origin='manual', status=200):
        server = self._serve([(status, b'ok'), (200, b'ok')])
        address = f'http://127.0.0.1:{server.server_port}'
        add_candidate(self.conn, address, collection_id=self.group, origin=origin)
        self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (address, country))
        self.conn.commit()
        return address, server

    def monitor(self, **changes):
        settings = dict(api_port=self.control.server_port, allow_private_search=True, allow_matches=True,
                        run_collection=self.group, run_profile=self.profile, run_revision=1, run_id='agent-run',
                        match_countries='DE,NL', budget_file=self.budget)
        return mcp_status.Monitor(**dict(settings, **changes))

    def test_scope_and_budget_must_cover_the_worker_before_submission(self):
        self.control = self.start(api.make_api_server(self.home, port=0))
        for change in (dict(allow_run=True), dict(allow_matches=False), dict(budget_file=None),
                       dict(match_job='job-0123456789abcdef'), dict(run_collection='public-base'),
                       dict(run_revision=0), dict(match_countries='ZZ')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.monitor(**change)
        for token in (self.issue(self.permissions, 'outside'), self.issue(self.permissions[:-1])):
            with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=token):
                self.assertIn('error', self.monitor().start_private_search('DE', 5))
        for rate, size in ((10, 2_000_000), (40, 1048576)):
            path = self.home / f'budget-{rate}'
            mcp_budget.initialize(path, rate, size)
            limited = self.monitor(budget_file=path).start_private_search('DE', 5)
            self.assertEqual(limited, {'error': 'monitor_limit'})
        self.assertFalse(self.wb.jobs().jobs())

    def test_separate_country_jobs_survive_replay_and_share_the_worker_allowance(self):
        self.control = self.start(api.make_api_server(self.home, port=0))
        first, de = self.member()
        second, nl = self.member('NL')
        view = self.monitor()
        receipt = view.start_private_search('de')
        another = view.start_private_search('NL')
        self.assertNotEqual(receipt['job_id'], another['job_id'])
        jobs = jobrunner.JobRunner(self.home).run_pending(limit=2)
        self.assertEqual([job['state'] for job in jobs], ['succeeded', 'succeeded'])
        self.assertEqual(view.private_matches('DE')['items'][0]['proxy'], first)
        self.assertEqual(view.private_matches('NL')['items'][0]['proxy'], second)
        restarted = self.monitor(allow_matches=False, match_export_file=self.export)
        self.assertEqual(restarted.private_matches('DE'), {'error': 'disabled'})
        self.assertEqual(restarted.export_private_matches('DE'), {'error': 'search_required'})
        self.assertEqual(restarted.start_private_search('DE'), receipt)
        self.assertEqual(restarted.export_private_matches('DE', 2), {'records': 0, 'found': 1, 'shortfall': 1})
        self.assertFalse(self.export.exists())
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(first),))
        self.conn.commit()
        self.assertEqual(restarted.export_private_matches('DE'), {'records': 0, 'found': 0, 'shortfall': 1})
        self.assertFalse(self.export.exists())
        self.assertEqual([len(s.requests) for s in (de, nl)], [2, 2])
        self.assertEqual(len(self.wb.jobs().jobs()), 2)
        self.assertLess(mcp_budget.Budget(self.budget).status()['bytes_left'], 12_000_000 - 3 * 1048576)

    def test_changed_approval_blocks_queued_and_resumed_work(self):
        self.control = self.start(api.make_api_server(self.home, port=0))
        _, server = self.member()
        for resume in (False, True):
            self.approve()
            monitor = self.monitor(run_id='resume' if resume else 'queued')
            result = monitor.start_private_search('DE')
            self.assertTrue(result.get('accepted'), result)
            key = result['job_id']
            if resume:
                self.wb.jobs().pause(key)
                self.wb.jobs().resume(key)
            self.policy.write_text(json.dumps(self.rules, indent=2))
            job, = jobrunner.JobRunner(self.home).run_pending()
            self.assertEqual(job['state'], 'failed')
            self.assertIn('error', monitor.private_matches('DE'))
            self.assertFalse(server.tunnels)

    def test_policy_revoked_after_initial_get_stops_confirmation(self):
        self.control = self.start(api.make_api_server(self.home, port=0))
        _, server = self.member()
        policy = self.policy

        class RevokeOnReply(list):
            def pop(self, index):
                policy.write_text('{}')
                return super().pop(index)

        server.answers = RevokeOnReply(server.answers)
        monitor = self.monitor()
        self.assertTrue(monitor.start_private_search('DE').get('accepted'))
        job, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(job['state'], 'failed')
        self.assertEqual([path for path, _ in server.requests], ['/ip'])
        self.assertEqual(monitor.private_matches('DE'), {'error': 'robots_refused'})

    def test_direct_api_refuses_plan_override_and_unconfirmed_profile(self):
        self.control = self.start(api.make_api_server(self.home, port=0))
        body = dict(private_find=True, no_sources=True, require_robots=True, countries='DE',
                    collection_id=self.group, profile_id=self.profile, profile_revision=1, want=1)
        with httpx.Client(base_url=f'http://127.0.0.1:{self.control.server_port}', trust_env=False,
                          headers={'Authorization': 'Bearer ' + self.token}) as client:
            for i, changes in enumerate((dict(confirm_plan=True, plan_id='example'),
                                         dict(advance_from='job-0123456789abcdef'), dict(no_sources=False))):
                reply = client.post('/v1/checks/run', json=dict(body, **changes),
                                    headers={'Idempotency-Key': f'invalid-{i}'})
                self.assertIn(reply.status_code, (400, 422))
            self.assertIn(client.post('/v1/checks/run', json=body).status_code, (400, 422))
        self.conn.execute("UPDATE profiles SET config=json_remove(config,'$.confirm_passed') WHERE id=?",
                          (self.profile,))
        self.conn.commit()
        self.assertEqual(self.monitor().start_private_search('DE'), {'error': 'robots_refused'})
        self.assertFalse(self.wb.jobs().jobs())

    def test_403_stops_before_confirmation_or_another_member_or_country(self):
        self.control = self.start(api.make_api_server(self.home, port=0))
        servers = [self.member(status=403)[1] for _ in range(2)]
        monitor = self.monitor()
        result = monitor.start_private_search('DE', 2)
        self.assertTrue(result.get('accepted'), result)
        job, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(job['state'], 'failed')
        self.assertEqual(sum(len(s.requests) for s in servers), 1)
        self.assertEqual(monitor.private_matches('DE'), {'error': 'robots_refused'})
        self.assertEqual(self.monitor().start_private_search('NL'), {'error': 'robots_refused'})
        self.assertEqual(len(self.wb.jobs().jobs()), 1)

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1', 'MCP SDK')
    def test_stdio_agent_end_to_end(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        owned = dict(self.member(origin='import' if i % 2 else 'manual') for i in range(5))
        _, other = self.member('NL')
        _, excluded = self.member(origin='public')
        control = self.start(api.make_api_server(self.home, port=0, execute_jobs=True))
        local = gateway.Background(self.home, port=0, token='local-fixture')
        self.addCleanup(local.close)
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_') or k == 'PYTHONPATH'}
        env.update(PROXY_WORKBENCH_MCP_KEY=self.token, PROXY_WORKBENCH_MCP_GATEWAY_TOKEN='local-fixture')
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench', 'mcp-status', '--api-port', str(control.server_port),
            '--gateway-port', str(local.port), '--budget-file', str(self.budget), '--budget-tool',
            '--allow-private-search', '--allow-matches', '--match-export-file', str(self.export),
            '--run-collection', self.group, '--run-profile', self.profile, '--run-revision', '1',
            '--run-id', 'agent-run', '--match-countries', 'DE,NL'], env=env)

        async def run():
            async with stdio_client(params) as streams, ClientSession(*streams) as client:
                await client.initialize()
                tools = {t.name for t in (await client.list_tools()).tools}
                self.assertTrue({'start_private_search', 'private_matches', 'export_private_matches'} <= tools)
                self.assertFalse({'start_run', 'cancel_run', 'export_run'} & tools)

                async def call(name, **args):
                    reply = await client.call_tool(name, args)
                    self.assertFalse(reply.model_dump(by_alias=True)['isError'], name)
                    for marker in (self.token, 'local-fixture', self.group, self.profile, str(self.home),
                                   'echo.example.test'):
                        self.assertFalse(marker in reply.model_dump_json(), name)
                    return json.loads(reply.content[0].text)

                self.assertEqual((await call('gateway_status'))['available'], 0)
                name = 'start_private_search'
                request = dict(country='DE', limit=5)
                for change in (dict(target='other'), dict(collection_id='other'), dict(require_robots=False),
                               dict(limit=True), dict(limit='5'), dict(max_bytes=999999), dict(path='other')):
                    denied = await client.call_tool(name, dict(request, **change))
                    self.assertTrue(denied.model_dump(by_alias=True)['isError'])
                self.assertEqual(await call(name, country='US'), {'error': 'invalid_country'})
                self.assertEqual(await call('private_matches', **request), {'error': 'search_required'})
                self.policy.write_text('{}')
                self.assertEqual(await call(name, **request), {'error': 'robots_refused'})
                self.assertFalse(self.wb.jobs().jobs())
                self.approve()
                before = await call('budget_status')
                receipt = await call(name, **request)
                self.assertTrue(receipt.get('accepted'), receipt)
                after = await call('budget_status')
                self.assertEqual(before['requests_left'] - after['requests_left'], 12)
                self.assertGreater(before['bytes_left'] - after['bytes_left'], 1048576)
                for _ in range(60):
                    progress = await call('job_status', job_id=receipt['job_id'])
                    if progress.get('state') not in ('queued', 'running'):
                        break
                    await asyncio.sleep(.2)
                record = self.wb.jobs().checkpoint(receipt['job_id'], 'execution')['state']
                self.assertEqual(progress.get('state'), 'succeeded', (record.get('stop_reason'), record.get('chain_stop')))
                self.assertEqual((progress['checked'], progress['passed'], progress['requests']), (5, 5, 10))
                found = await call('private_matches', **request)
                self.assertEqual(found.get('found'), 5, found)
                self.assertEqual({row['proxy'] for row in found['items']}, set(owned))
                self.assertTrue(all(row['checked_at'] < row['valid_until'] for row in found['items']))
                self.policy.write_text('{}')
                self.assertEqual(await call('private_matches', **request), {'error': 'robots_refused'})
                self.assertEqual(await call('export_private_matches', **request), {'error': 'robots_refused'})
                self.assertFalse(self.export.exists())
                self.approve()
                report = await call('export_private_matches', **request)
                self.assertEqual(report, dict(records=5, bytes=self.export.stat().st_size))
                self.assertEqual(json.loads(self.export.read_bytes()), found)
                self.assertEqual(await call(name, **request), receipt)
                self.assertEqual(len(self.wb.jobs().jobs()), 1)
                self.assertEqual(await call(name, country='DE', limit=4), {'error': 'run_conflict'})
                self.assertEqual((await call('budget_status'))['scope'], 'shared_file')

        asyncio.run(asyncio.wait_for(run(), 40))
        self.assertFalse(other.tunnels or excluded.tunnels)
        for server in owned.values():
            self.assertEqual([path for path, _ in server.requests], ['/ip', '/ip'])
            self.assertTrue(all('Authorization' not in h and 'Proxy-Authorization' not in h
                                for _, h in server.requests))


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class BrowserPresets(unittest.TestCase):
    _serve = tls.ExitSampleTLSTests._serve

    def test_owner_exports_one_metered_port_and_the_port_denies_other_origins(self):
        from proxy_workbench.vpn.sharing import usage as device_usage, grants as vpn_grants
        from proxy_workbench.proxies.own import check as personal_check
        from proxy_workbench.desktop.updates import version_notice
        from proxy_workbench.vpn import personal as vpn_personal
        from tests.support.web_support import ServerFixture

        tls.ExitSampleTLSTests.setUp(self)
        trust = ssl.create_default_context(cafile=str(self.ca))
        self.enterContext(patch.object(proxytool, 'TLS', trust))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        # Pin the synthetic upstream to our non-forwarding TLS fixture.
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        upstream = self._serve([(200, b'ok')] * 3)
        server = ServerFixture(self.home)
        self.addCleanup(server.close)
        desk = server.app.personal
        desk._factory = lambda: None

        def post(path, code=200, **values):
            reply = server.client.post('/api/' + path, json=values)
            self.assertEqual(reply.status_code, code)
            self.assertNotIn('private-pass', reply.text)
            return reply.json()

        text = f'http://synthetic:private-pass@private.invalid:{upstream.server_port}'
        preview = post('personal/preview', text=text)
        item, = post('personal/import', storage='session', ticket=preview['ticket'])['items']
        access = item['id']
        post('personal/check', ids=[access], target=tls.ECHO_URL)
        desk.worker.join(5)
        self.assertEqual(post('personal/list')['items'][0]['status'], 'passed')
        candidates = vpn_personal.PersonalPool(desk).candidates()
        selection = [{k: item[k] for k in ('id', 'revision', 'storage')}]
        policy = dict(schema=1, rules=[dict(match='echo.example.test', action='allow')])
        grants = vpn_grants.GrantStore(self.home)
        grant = grants.issue(selection, available=candidates, confirm=True, destination_policy=policy)
        device = grant.grant['id']
        usage = device_usage.DeviceUsageStore(self.home)
        usage.set_policy(device, limit_bytes=None, confirm=True)
        post('personal/connect', ids=[access], confirm=True, device_id=device)
        for tool in ('playwright-mcp', 'browser-use'):
            self.assertEqual(post('developer-export', 400, tool=tool, gateway='personal'), {'code': 'device_denied'})
        post('personal/disconnect')
        usage.set_policy(device, limit_bytes=65536, confirm=True)
        post('personal/connect', ids=[access], confirm=True, device_id=device)
        proxy = f'http://127.0.0.1:{desk.listener.port}'
        for tool in ('playwright-mcp', 'browser-use'):
            denied = post('developer-export', 400, tool=tool, gateway='public')
            self.assertEqual(denied, {'code': 'device_denied'})
            reply = post('developer-export', tool=tool, gateway='personal')
            self.assertNotIn('private.invalid', json.dumps(reply))
            self.assertEqual(reply['approved'], ['echo.example.test'])
            settings = json.loads(reply['content'])
            self.assertEqual(json.loads(reply['command']), settings)
            if tool == 'playwright-mcp':
                browser = settings['mcpServers']['workbench-browser']
                self.assertEqual(browser, dict(command=tool, args=['--isolated', '--proxy-server', proxy,
                                                                   '--allowed-origins', 'https://echo.example.test']))
                port_url = browser['args'][2]
            else:
                self.assertEqual(settings, dict(proxy=dict(server=proxy), allowed_domains=['echo.example.test']))
                port_url = settings['proxy']['server']
            with httpx.Client(proxy=port_url, verify=trust, trust_env=False, timeout=4) as browser_client:
                with self.assertRaises(httpx.ProxyError):
                    browser_client.get('https://outside.invalid/ip')
                self.assertEqual(browser_client.get(tls.ECHO_URL).content, b'ok')
        self.assertEqual([dst for dst, _ in upstream.tunnels], ['echo.example.test:443'] * 3)
        post('personal/disconnect')
        totals = sorted(row['total_bytes'] for row in usage.sessions(device_id=device))
        self.assertEqual(len(totals), 2)
        self.assertEqual(totals[0], 0)
        self.assertTrue(0 < totals[1] <= 65536)
        post('developer-export', 409, tool='browser-use', gateway='personal')
