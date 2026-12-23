"""Cancellation is bound to the single approved submission. No worker or external traffic."""
import asyncio
from dataclasses import replace
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations.mcp import status as mcp_status
from tests.proxies.checks import test_mcp_run136 as fixture
from tests.integrations.mcp.test_mcp_jobs import FakeServer


class CancelRun(unittest.TestCase):
    start = fixture.ApprovedRun.start
    listener = fixture.ApprovedRun.listener

    def setUp(self):
        fixture.ApprovedRun.setUp(self)
        self.owner = replace(self.identity, permissions=self.identity.permissions | {'jobs.control'})
        self.keys.principals[self.owner.key_id] = self.owner

    def monitor(self, **changes):
        return fixture.ApprovedRun.monitor(self, allow_cancel=True, **changes)

    def test_cli_opt_in_and_no_caller_selected_job(self):
        with self.assertRaises(ValueError):
            mcp_status.Monitor(allow_cancel=True)
        with self.assertRaises(ValueError):
            fixture.ApprovedRun.monitor(self, allow_cancel=1)
        ordinary = fixture.ApprovedRun.monitor(self)
        self.assertEqual(ordinary.cancel_run(), {'error': 'disabled'})
        sdk = {'mcp.server': SimpleNamespace(MCPServer=FakeServer),
               'mcp.types': SimpleNamespace(ToolAnnotations=dict),
               'mcp.server.mcpserver.exceptions': SimpleNamespace(ToolError=ValueError)}
        servers = []
        with patch.dict(sys.modules, sdk), patch.object(
                FakeServer, 'run', lambda server, transport: servers.append(server), create=True):
            self.assertNotIn('cancel_run', mcp_status.build_server(ordinary).tools)
            self.assertEqual(__main__.main([
                'mcp-status', '--api-port', str(self.control.server_port), '--allow-run', '--allow-cancel',
                '--run-collection', self.group, '--run-profile', fixture.SETTINGS['run_profile'],
                '--run-revision', '1', '--run-id', fixture.SETTINGS['run_id']]), 0)
            server, = servers
            cancel, annotations = server.tools['cancel_run']
            self.assertEqual(annotations, dict(readOnlyHint=False, destructiveHint=True,
                                               idempotentHint=True, openWorldHint=False))
            self.assertEqual(cancel(), {'error': 'run_required'})
            own = server.tools['start_run'][0]()['job_id']
            other = self.monitor(run_id='unrelated').start_run()['job_id']
            with self.assertRaisesRegex(ValueError, 'accepts no arguments'):
                asyncio.run(server.call_tool('cancel_run', {'job_id': other}))
            self.assertEqual(self.store.job(own).state, 'queued')
            server.tools['job_status'][0](other)
            self.store.pause(own)
            self.assertEqual(cancel(), {'state': 'cancelled'})
            self.assertEqual(cancel(), {'state': 'cancelled'})
            self.assertEqual(self.store.job(own).state, 'cancelled')
            self.assertEqual(self.store.job(other).state, 'queued')

    def test_restart_requires_same_submission_and_current_access(self):
        job_id = self.monitor().start_run()['job_id']
        monitor = self.monitor()
        monitor.job(job_id)
        self.assertEqual(monitor.cancel_run(), {'error': 'run_required'})
        self.assertEqual(monitor.start_run()['job_id'], job_id)
        substitute = replace(self.owner, key_id='another-key')
        self.keys.principals[substitute.key_id] = substitute
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=substitute.key_id):
            self.assertEqual(monitor.cancel_run(), {'error': 'access_denied'})
            self.assertEqual(monitor.start_run(), {'error': 'access_denied'})
        for principal in (self.identity, replace(self.owner, permissions={'jobs.control'}),
                          replace(self.owner, revoked_at=1), replace(self.owner, collections=('other',))):
            self.keys.principals[self.owner.key_id] = principal
            self.assertIn('error', monitor.cancel_run())
            self.assertEqual(self.store.job(job_id).state, 'queued')
        self.keys.principals[self.owner.key_id] = self.owner
        self.assertEqual(monitor.cancel_run(), {'state': 'cancelled'})
        self.assertEqual(len(self.store.jobs()), 1)

    def test_changed_binding_or_finished_job_never_posts(self):
        monitor = self.monitor()
        job_id = monitor.start_run()['job_id']
        original = monitor._read(f'/v1/jobs/{job_id}?progress=true&eta=true', key=True, strict=True)
        for changes in (dict(id='job-0000000000000000'), dict(kind='check'), dict(collection_id='other'),
                        dict(profile_revision=True), dict(input_digest='a' * 64), dict(no_sources=False),
                        dict(scope=dict(original['scope'], filters={})), dict(scope=None)):
            with patch.object(monitor, '_read', return_value=dict(original, **changes)) as read:
                self.assertEqual(monitor.cancel_run(), {'error': 'invalid_response'})
                self.assertEqual(read.call_count, 1)
        self.store.fail(job_id, reason_code='fixture')
        self.assertEqual(monitor.cancel_run(), {'error': 'run_finished'})
        self.assertEqual(self.store.job(job_id).state, 'failed')

    def test_budget_and_post_receipt(self):
        monitor = self.monitor(per_minute=4)
        job_id = monitor.start_run()['job_id']
        self.assertEqual(monitor.cancel_run(), {'error': 'monitor_limit'})
        self.assertEqual(self.store.job(job_id).state, 'queued')
        monitor = self.monitor()
        self.assertEqual(monitor.start_run()['job_id'], job_id)
        read = monitor._read

        def changed(path, **kw):
            value = read(path, **kw)
            return dict(value, input_digest='private-marker') if kw.get('cancel') else value

        with patch.object(monitor, '_read', changed):
            self.assertEqual(monitor.cancel_run(), {'error': 'invalid_response'})
        self.assertEqual(self.store.job(job_id).state, 'cancelled')
        self.assertEqual(monitor.cancel_run(), {'state': 'cancelled'})
