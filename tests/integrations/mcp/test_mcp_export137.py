"""Private, one-shot export of only the operator-approved run, over loopback."""
import asyncio
from dataclasses import replace
import importlib.util
import json
import os
import stat
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.integrations.mcp import status as mcp_status
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_mcp_run136 as fixture
from tests.support.workbench_support import add_candidate


ADDRESS = 'http://192.0.2.7:8080'


class RunExport(unittest.TestCase):
    start = fixture.ApprovedRun.start
    listener = fixture.ApprovedRun.listener

    def setUp(self):
        fixture.ApprovedRun.setUp(self)
        self.target = self.home / 'private-report.json'
        self.identity = replace(self.identity, permissions=self.identity.permissions | {'read.results', 'read.results.detail'})
        self.keys.principals[self.identity.key_id] = self.identity
        add_candidate(self.store._conn, ADDRESS, collection_id=self.group)
        add_candidate(self.store._conn, 'http://192.0.2.8:8080')
        self.store._conn.commit()

    def monitor(self, **changes):
        config = dict(allow_export=True, export_file=self.target)
        return fixture.ApprovedRun.monitor(self, **dict(config, **changes))

    def finish(self, job_id):
        def client(proxy, config):
            self.assertEqual(proxy, ADDRESS)
            return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b'ok')),
                                     trust_env=False)
        with patch.object(proxytool, 'proxy_client', client):
            report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual((report['job_id'], report['state']), (job_id, 'succeeded'))

    def test_write_failure_does_not_publish_a_truncated_file(self):
        monitor = self.monitor()
        self.finish(monitor.start_run()['job_id'])
        with patch('proxy_workbench.base.local_files.os.fsync', side_effect=OSError):
            self.assertEqual(monitor.export_run(), {'error': 'export_unavailable'})
        self.assertFalse(self.target.exists())
        self.assertFalse(list(self.target.parent.glob('.pwb-write-*')))
        self.assertEqual(monitor.export_run()['records'], 1)

    def test_operator_and_local_job_binding_private_file_no_replace(self):
        for changes in (dict(allow_export=1), dict(export_file=None), dict(allow_export=False),
                        dict(export_file='relative.json'), dict(export_file=self.home / '..' / 'escape.json')):
            with self.assertRaises(ValueError):
                self.monitor(**changes)
        with self.assertRaises(ValueError):
            mcp_status.Monitor(allow_export=True, export_file=self.target)
        self.assertEqual(fixture.ApprovedRun.monitor(self).export_run(), {'error': 'disabled'})
        monitor = self.monitor()
        self.assertEqual(monitor.export_run(), {'error': 'run_required'})
        job_id = monitor.start_run()['job_id']
        self.assertEqual(monitor.export_run(), {'error': 'run_not_succeeded'})
        self.assertFalse(self.target.exists())
        self.finish(job_id)
        other = self.monitor()
        other.job(job_id)
        self.assertEqual(other.export_run(), {'error': 'run_required'})
        result = monitor.export_run()
        self.assertNotIn('error', result)
        content = self.target.read_bytes()
        self.assertEqual(result, {'records': 1, 'bytes': len(content)})
        doc = json.loads(content)
        self.assertEqual((doc['job_id'], doc['collection_id'], doc['profile_id'], doc['profile_revision']),
                         (job_id, self.group, fixture.SETTINGS['run_profile'], 1))
        self.assertEqual([r['proxy'] for r in doc['results']], [ADDRESS])
        self.assertTrue(doc['results'][0]['passed'])
        for marker in ('fixture-only', 'service.invalid', self.identity.key_id, '192.0.2.8'):
            self.assertNotIn(marker.encode(), content)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        self.assertEqual(monitor.export_run(), {'error': 'export_exists'})
        self.assertEqual(self.target.read_bytes(), content)
        self.assertFalse((self.home / 'exports' / 'current.json').exists())

    def test_removed_permission_scope_and_link_at_destination_refuse(self):
        monitor = self.monitor()
        self.finish(monitor.start_run()['job_id'])
        for permission in ('read.results', 'read.results.detail', 'jobs.read'):
            self.keys.principals[self.identity.key_id] = replace(
                self.identity, permissions=self.identity.permissions - {permission})
            self.assertEqual(monitor.export_run(), {'error': 'access_denied'})
        self.keys.principals[self.identity.key_id] = replace(self.identity, collections=('other',))
        self.assertIn('error', monitor.export_run())
        self.assertFalse(self.target.exists())
        self.keys.principals[self.identity.key_id] = self.identity
        with patch.object(mcp_status, '_EXPORT_BYTES', 1):
            self.assertEqual(monitor.export_run(), {'error': 'export_limit'})
        self.assertFalse(self.target.exists())
        if os.name == 'posix':
            missing = self.home / 'other-report'
            self.target.symlink_to(missing)
            self.assertEqual(monitor.export_run(), {'error': 'export_exists'})
            self.assertFalse(missing.exists())

    def test_incomplete_stream_wrong_job_and_credentialed_address_refuse(self):
        monitor = self.monitor()
        job_id = monitor.start_run()['job_id']
        self.finish(job_id)
        saved = monitor._read
        data = dict(proxy=ADDRESS, state='done', passed=True, reused=False)
        event = dict(job_id=job_id, seq=4, type='check.result', data=data)
        def frame(e):
            return apiv1.EventStream('results:' + job_id, [e], lambda: 1)._frame(e).encode()
        valid = frame(event)
        for payload in (b'', valid[:-1], valid * 21, frame(dict(event, job_id='other')),
                        frame(dict(event, data=dict(data, proxy='http://user:secret@fixture.invalid:80')))):
            def read(path, **kw):
                return payload if kw.get('stream') else saved(path, **kw)
            with patch.object(monitor, '_read', read):
                self.assertIn('error', monitor.export_run())
            self.assertFalse(self.target.exists())

    def test_change_at_handoff_and_expired_budget_leave_no_file(self):
        monitor = self.monitor()
        self.finish(monitor.start_run()['job_id'])
        read = monitor._read
        for changes in (dict(input_digest='a' * 64), dict(profile_revision=2), dict(collection_id='elsewhere')):
            calls = []

            def changed(path, **kw):
                result = read(path, **kw)
                calls.append(path)
                return dict(result, **changes) if len(calls) == 3 else result

            with patch.object(monitor, '_read', changed):
                self.assertEqual(monitor.export_run(), {'error': 'invalid_response'})
            self.assertEqual(len(calls), 3)
            self.assertFalse(self.target.exists())
        with patch.object(mcp_status, '_EXPORT_TIMEOUT', 0):
            self.assertEqual(monitor.export_run(), {'error': 'unavailable'})
        self.assertFalse(self.target.exists())

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1', 'MCP SDK')
    def test_sdk_has_no_model_selected_job_or_file(self):
        from mcp.server.mcpserver.exceptions import ToolError

        monitor = self.monitor()
        self.finish(monitor.start_run()['job_id'])

        async def run():
            server = mcp_status.build_server(monitor)
            tools = {t.name: t for t in await server.list_tools()}
            self.assertEqual(tools['export_run'].input_schema['properties'], {})
            with self.assertRaises(ToolError):
                await server.call_tool('export_run', {'job_id': 'other', 'path': 'elsewhere.json'})
            result = await server.call_tool('export_run', {})
            self.assertEqual(json.loads(result.content[0].text)['records'], 1)
            for marker in (ADDRESS, str(self.home), self.group, self.identity.key_id):
                self.assertNotIn(marker, result.model_dump_json())

        asyncio.run(run())
