"""Owner CLI and production pipe handling, with simulated Windows APIs on POSIX."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.mcp import browser_use as use, playwright_windows as win
from tests.integrations.mcp import test_winmcp207 as fixture


@unittest.skipUnless(os.name == 'posix', 'use local file descriptors for Win32 handles')
class WindowsBrowserUse(unittest.TestCase):
    size = staticmethod(fixture.WindowsProbe.size)

    def setUp(self):
        fixture.WindowsProbe.setUp(self)
        self.enterContext(patch.object(use, 'os', SimpleNamespace(name='nt')))
        self.python = self.programs / 'Isolated client/Scripts/python.exe'
        self.client = Path(use.__file__).with_name('browser_use_client.py')
        self.content = self.config.read_text()
        self.profile = {'proxy': {'server': fixture.PROXY}, 'allowed_domains': [fixture.OWNER]}
        self.config.write_text(json.dumps(self.profile))
        self.ready = b'R'
        self.status = b'200'

    def measure(self, endpoint, body):
        self.assertEqual(endpoint, '/api/developer-export')
        self.assertEqual(body['action'], 'playwright-meter')
        return dict(routed=False, port=23456, revision='a' * 64, content=self.content,
                    limit_bytes=1000, remaining_bytes=900 if len(self.requests) == 2 else 1000)

    def create(self, exe, command, process, thread, inherit, flags, env, cwd, startup, info):
        self.assertEqual(exe, str(self.python))
        self.assertEqual(command.value, subprocess.list2cmdline([self.python, '-I', '-B', self.client]))
        self.assertNotIn(fixture.TOKEN, env[:])
        self.assertNotIn('PYTHONPATH', env[:])
        self.assertNotIn('NODE_OPTIONS', env[:])
        self.assertEqual(self.folder.call_args.args[0], Path(cwd))
        handles = startup._obj
        self.reader, self.writer = os.dup(handles.stdin), os.dup(handles.stdout)
        self.addCleanup(os.close, self.reader)
        self.addCleanup(os.close, self.writer)
        os.set_blocking(self.reader, False)
        info._obj.process, info._obj.thread, info._obj.pid = 101, 102, 103
        return 1

    def respond(self, fd):
        if not self.requests:
            data = os.read(self.reader, 16384)
            self.assertNotIn(fixture.TOKEN.encode(), data)
            request = json.loads(data)
            self.assertEqual(request['version'], use.VERSION)
            self.assertEqual(request['profile'], self.profile)
            self.assertEqual(request['url'], 'https://' + fixture.OWNER + '/probe')
            self.assertEqual(request['chrome'], str(self.programs / 'Google/Chrome/Application/chrome.exe'))
            self.requests.append('initialize')
            return os.write(self.writer, self.ready)
        if len(self.requests) == 1:
            self.assertEqual(self.meter.call_count, 2)
            self.assertEqual(os.read(self.reader, 16384), b'go\n')
            self.requests.append('go')
            return os.write(self.writer, self.status[:1])
        return os.write(self.writer, self.status[1:])

    def probe(self, client=None):
        output = io.StringIO()
        session = json.dumps(dict(api_port=12345, api_token=fixture.TOKEN, access_id='acc_' + '1' * 24))
        with patch.object(sys, 'stdin', io.StringIO(session)), redirect_stdout(output):
            code = use.main(['--config', str(self.config), '--confirm-owner', fixture.OWNER,
                             '--path', '/probe', '--robots', str(self.rules),
                             '--client-python', str(client or self.python)])
        report = json.loads(output.getvalue())
        self.assertEqual(code, 0 if report['ok'] else 1)
        self.assertFalse(list(self.home.glob('pwb-mcp-*')))
        for private in (fixture.TOKEN, fixture.OWNER, str(self.home)):
            self.assertNotIn(private, output.getvalue())
        self.fallback.assert_not_called()
        return report

    def test_fragmented_status_with_owner_meter(self):
        result = self.probe()
        self.assertEqual(result, dict(ok=True, browser_use=use.VERSION, http_status=200,
                                      limit_bytes=1000, remaining_bytes=900, measured_bytes=100))
        self.assertEqual(self.requests, ['initialize', 'go'])
        self.assertEqual(self.pin.call_count, 3)
        self.assertEqual([x.args[0] for x in self.api.CloseHandle.call_args_list], [102, fixture.JOB, 101])

    def test_fails_closed_before_setup(self):
        for invalid in ('python.exe', self.python.parent / 'other.exe'):
            self.assertEqual(self.probe(invalid)['error'], 'browser_use_unavailable')
        self.identity.side_effect = win.VpnError('ordinary_user_required')
        self.assertEqual(self.probe()['error'], 'browser_use_unavailable')
        self.api.CreateProcessW.assert_not_called()

    def test_bad_version_never_releases_the_page(self):
        self.ready = b'V'
        self.assertEqual(self.probe()['error'], 'browser_use_version_refused')
        self.assertEqual(self.requests, ['initialize'])
        self.assertEqual(os.read(self.reader, 1), b'')

    def test_rate_limit_has_one_request(self):
        self.status = b'429'
        result = self.probe()
        self.assertEqual((result['ok'], result['http_status'], result['measured_bytes']), (False, 429, 100))
        self.assertEqual(self.requests, ['initialize', 'go'])

    def test_timeout_never_reports_success(self):
        self.api.WaitForSingleObject.side_effect = [258, 0]
        self.assertEqual(self.probe()['error'], 'browser_use_timeout')
        self.assertEqual(self.meter.call_count, 2)
