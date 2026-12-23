"""Private search to a fixed local file through the real loopback API and optional stdio SDK."""
import asyncio
from dataclasses import replace
import importlib.util
import json
import os
import stat
import sys
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.integrations.mcp import robots as mcp_robots, status as mcp_status
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_mcp_run136 as fixture
from tests.support.workbench_support import add_candidate


class MatchExport(unittest.TestCase):
    start = fixture.ApprovedRun.start
    listener = fixture.ApprovedRun.listener

    def setUp(self):
        fixture.ApprovedRun.setUp(self)
        self.profile = fixture.SETTINGS['run_profile']
        self.target = self.home / 'selected.json'
        self.policy = self.home / 'mcp-robots.json'
        self.rules = dict(collection_id=self.group, profile_id=self.profile, profile_revision=1,
                          origins={'https://service.invalid': 'User-agent: *\nAllow: /fixture-only$'})
        self.policy.write_text(json.dumps(self.rules))
        conn = self.store._conn
        self.addresses = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]
        for address, country, origin in zip(self.addresses, ('DE', 'NL', 'DE', 'DE'),
                                           ('manual', 'manual', 'import', 'public')):
            add_candidate(conn, address, collection_id=self.group, origin=origin)
            conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (address, country))
        conn.commit()
        body = dict(private_find=True, no_sources=True, collection_id=self.group,
                    profile_id=self.profile, profile_revision=1, countries='DE,NL', want=3)
        headers = {'Host': '127.0.0.1:8766', 'Authorization': 'Bearer ' + self.identity.key_id,
                   'Content-Type': 'application/json', 'Idempotency-Key': 'private-fixture'}
        request = apiv1.Request('POST', '/v1/checks/run', headers=headers, body=json.dumps(body).encode())
        receipt = apiv1.ApiV1(api.WorkbenchService(self.home), self.keys).handle(request)
        self.assertEqual(receipt.status_code, 202, receipt.json())
        self.job = receipt.json()['job_id']
        self.assertEqual(receipt.json()['items'], 3)
        self.identity = replace(self.identity, permissions=frozenset({'jobs.read', 'read.results', 'read.results.detail'}))
        self.keys.principals[self.identity.key_id] = self.identity
        self.settings = dict(api_port=self.control.server_port, match_job=self.job,
                             match_collection=self.group, match_countries='DE,NL')

    def monitor(self, **changes):
        settings = dict(self.settings, match_export_file=self.target, match_robots_data=self.home)
        return mcp_status.Monitor(**dict(settings, **changes))

    def finish(self):
        def client(proxy, config):
            self.assertIn(proxy, self.addresses[:3])
            return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b'ok')),
                                     trust_env=False)
        with patch.object(proxytool, 'proxy_client', client):
            report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual((report['job_id'], report['state']), (self.job, 'succeeded'))

    def test_exact_count_approved_scope_and_no_replace(self):
        monitor = self.monitor()
        self.assertEqual(monitor.private_matches('DE'), {'error': 'disabled'})
        self.assertEqual(monitor.export_private_matches('DE'), {'error': 'job_not_succeeded'})
        self.finish()
        read = mcp_status.Monitor(**self.settings, allow_matches=True)
        self.assertEqual(read.export_private_matches('DE'), {'error': 'disabled'})
        self.assertEqual(read.private_matches('nl')['items'][0]['proxy'], self.addresses[1])
        self.assertEqual(monitor.export_private_matches('DE', 3), dict(records=0, found=2, shortfall=1))
        self.assertFalse(self.target.exists())
        result = monitor.export_private_matches('de', 2)
        self.assertEqual(result.get('records'), 2, result)
        content = self.target.read_bytes()
        self.assertEqual(result, dict(records=2, bytes=len(content)))
        doc = json.loads(content)
        self.assertEqual(doc, dict(items=doc['items'], found=2, shortfall=0))
        self.assertEqual([item['proxy'] for item in doc['items']], self.addresses[:3:2])
        for item in doc['items']:
            self.assertEqual(set(item), {'proxy', 'country', 'checked_at', 'valid_until'})
            self.assertEqual(item['country'], 'DE')
            self.assertLess(item['checked_at'], item['valid_until'])
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        self.assertEqual(monitor.export_private_matches('NL'), {'error': 'export_exists'})
        self.assertEqual(self.target.read_bytes(), content)

    def test_operator_options_and_metered_api_permissions(self):
        for changes in (dict(allow_matches=True), dict(match_export_file=None), dict(match_robots_data=None),
                        dict(match_robots_data='relative'), dict(match_export_file='relative.json'),
                        dict(match_collection='public-base'), dict(match_countries='ZZ')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.monitor(**changes)
        self.finish()
        monitor = self.monitor(match_countries='NL,FR', per_minute=1)
        self.assertEqual(monitor.export_private_matches('DE'), {'error': 'invalid_country'})
        for invalid in (True, '1', 0, 21):
            self.assertEqual(monitor.export_private_matches('NL', invalid), {'error': 'invalid_limit'})
        self.assertEqual(monitor.export_private_matches('FR'), {'error': 'invalid_country'})
        self.assertEqual(monitor.export_private_matches('NL'), {'error': 'monitor_limit'})
        self.assertEqual(self.monitor(max_bytes=1).export_private_matches('NL'), {'error': 'response_limit'})
        for permission in self.identity.permissions:
            self.keys.principals[self.identity.key_id] = replace(
                self.identity, permissions=self.identity.permissions - {permission})
            self.assertEqual(self.monitor().export_private_matches('NL'), {'error': 'access_denied'})
        self.keys.principals[self.identity.key_id] = self.identity
        self.store._conn.execute("UPDATE membership SET origin='public' WHERE collection_id=?", (self.group,))
        self.store._conn.commit()
        self.assertEqual(self.monitor().export_private_matches('NL'), dict(records=0, found=0, shortfall=1))
        self.assertFalse(self.target.exists())

    def test_policy_must_currently_allow_all_targets_of_this_exact_job(self):
        self.finish()
        monitor = self.monitor()
        for policy in (dict(self.rules, profile_revision=2), dict(self.rules, collection_id='another'),
                       dict(self.rules, origins={'https://service.invalid': 'User-agent: *\nDisallow: /'}),
                       dict(self.rules, origins={'https://service.invalid': 'User-agent: *\nAllow: /other'}),
                       dict(collection_id=self.group, profile_id=self.profile, profile_revision=1,
                            origin='https://service.invalid', robots_txt='User-agent: *\nAllow: /')):
            self.policy.write_text(json.dumps(policy))
            self.assertEqual(monitor.export_private_matches('NL'), {'error': 'robots_refused'})
        self.policy.write_text(json.dumps(self.rules))
        os.utime(self.policy, (1, 1))
        self.assertEqual(monitor.export_private_matches('NL'), {'error': 'robots_refused'})
        self.policy.write_text(json.dumps(self.rules))
        with patch.object(monitor, '_read', return_value=dict(
                monitor._read(f'/v1/jobs/{self.job}?matches=true', key=True, strict=True), input_digest='f' * 64)):
            self.assertEqual(monitor.export_private_matches('NL'), {'error': 'robots_refused'})
        self.assertFalse(self.target.exists())

    def test_unsafe_stale_and_interrupted_results_fail_closed(self):
        self.finish()
        monitor = self.monitor()
        job = monitor._read(f'/v1/jobs/{self.job}?matches=true', key=True, strict=True)
        page = job['matches']
        first, *rest = page['items']
        for changes in (dict(state='partial'), dict(stop_reason='RATE_LIMITED'), dict(stop_reason='unknown'),
                        dict(target_status=503), dict(no_sources=False), dict(matches=dict(page, as_of=time.time()-5)),
                        dict(matches=dict(page, items=[dict(first, proxy='http://user:secret@example.invalid:80'), *rest])),
                        dict(matches=dict(page, items=[dict(first, passed=False), *rest])),
                        dict(matches=dict(page, items=[dict(first, confirmed=False), *rest])),
                        dict(matches=dict(page, items=[dict(first, valid_until=page['as_of']), *rest])),
                        dict(matches=dict(page, items=[first, first, rest[-1]]))):
            with patch.object(monitor, '_read', return_value=dict(job, **changes)):
                self.assertIn('error', monitor.export_private_matches('DE'))
        self.assertFalse(self.target.exists())

    def test_expiry_during_policy_check_cannot_produce_a_partial_file(self):
        self.finish()
        monitor = self.monitor()
        job = monitor._read(f'/v1/jobs/{self.job}?matches=true', key=True, strict=True)
        stamp = job['matches']['as_of']
        job['matches']['items'][0]['valid_until'] = stamp + 1
        now = [stamp]

        def verify(data, snapshot):
            now[0] += 1
            return True

        with (patch.object(monitor, '_read', return_value=job),
              patch.object(mcp_robots, 'permits_export', side_effect=verify),
              patch.object(time, 'time', side_effect=lambda: now[0])):
            self.assertEqual(monitor.export_private_matches('DE', 2), dict(records=0, found=1, shortfall=1))
        self.assertFalse(self.target.exists())

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1', 'MCP SDK')
    def test_stdio_returns_only_counts_and_refuses_overrides(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self.finish()
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_') or k == 'PYTHONPATH'}
        env['PROXY_WORKBENCH_MCP_KEY'] = self.identity.key_id
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench.mcp_status', '--api-port', str(self.control.server_port),
            '--match-job', self.job, '--match-collection', self.group, '--match-countries', 'DE',
            '--match-robots-data', str(self.home), '--match-export-file', str(self.target),
            '--per-minute', '2'], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {t.name: t for t in (await client.list_tools()).tools}
                    self.assertFalse({'private_matches', 'start_run', 'export_run'} & tools.keys())
                    name = 'export_private_matches'
                    spec = tools[name].model_dump(by_alias=True)
                    self.assertEqual(set(spec['inputSchema']['properties']), {'country', 'limit'})
                    self.assertFalse(spec['annotations']['readOnlyHint'])
                    self.assertFalse(spec['annotations']['openWorldHint'])
                    for change in (dict(path='other'), dict(job_id='other'), dict(limit=True), dict(limit='2')):
                        denied = await client.call_tool(name, dict(country='DE', **change))
                        self.assertTrue(denied.model_dump(by_alias=True)['isError'])
                    self.policy.write_text('{}')
                    refusal = await client.call_tool(name, dict(country='DE'))
                    self.assertEqual(json.loads(refusal.content[0].text), {'error': 'robots_refused'})
                    self.assertFalse(self.target.exists())
                    self.policy.write_text(json.dumps(self.rules))
                    reply = await client.call_tool(name, dict(country='DE', limit=2))
                    self.assertEqual(json.loads(reply.content[0].text), dict(records=2, bytes=self.target.stat().st_size))
                    for marker in ('192.0.2.', str(self.home), self.job, self.group, self.identity.key_id, 'service.invalid'):
                        self.assertNotIn(marker, reply.model_dump_json())
                    exhausted = await client.call_tool(name, dict(country='DE'))
                    self.assertEqual(json.loads(exhausted.content[0].text), {'error': 'monitor_limit'})
        asyncio.run(asyncio.wait_for(run(), 30))
