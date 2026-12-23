"""Run the owner CLI against simulated Windows APIs and local anonymous pipes."""
from contextlib import nullcontext, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.integrations.dev import export as developer_export
from proxy_workbench.integrations.mcp import playwright as mcp_playwright, playwright_stdio as stdio
from proxy_workbench.integrations.mcp import playwright_windows as win


OWNER = 'owned.example.test'
PROXY = 'http://127.0.0.1:23456'
TOKEN = 'x' * 43
JOB = 2 ** 35


@unittest.skipUnless(os.name == 'posix', 'Win32 API simulation uses POSIX fd handles')
class WindowsProbe(unittest.TestCase):
    def setUp(self):
        def replace(obj, name, **kwargs):
            return self.enterContext(patch.object(obj, name, **kwargs))

        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.programs = self.home / 'Program Files'
        self.prefix = self.programs / 'nodejs'
        self.package = self.prefix / 'node_modules/@playwright/mcp'
        files = {key: key.encode() for key in stdio._PINNED}
        for key, data in files.items():
            dest = self.package / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        replace(stdio, '_PINNED', new={key: hashlib.sha256(data).hexdigest() for key, data in files.items()})
        replace(stdio, 'os', new=SimpleNamespace(name='nt'))
        replace(win.vpn_core_windows, 'supported', return_value=True)
        self.acls = replace(win.vpn_core_windows, '_supports_acls', return_value=True)
        self.identity = replace(win.win, '_identity')
        replace(win.win, '_local_paths')
        replace(win, '_folder', side_effect={0x26: self.programs, 0x1C: self.home}.__getitem__)
        self.pin = replace(win, '_pin', side_effect=lambda file: nullcontext())
        self.folder = replace(win.dns_lab_windows, '_pin', return_value=nullcontext())
        replace(win.vpn_local_routes, '_windows_directory', return_value=Path('Windows/System32'))
        replace(os, 'O_BINARY', create=True, new=0)
        replace(os, 'set_handle_inheritable', create=True)
        crt = SimpleNamespace(open_osfhandle=lambda fd, _: fd, get_osfhandle=lambda fd: fd)
        pipes = SimpleNamespace(CreatePipe=lambda *args: os.pipe(), CloseHandle=os.close)
        self.enterContext(patch.dict(sys.modules, msvcrt=crt, _winapi=pipes))
        self.api = Mock()
        replace(win.jobs, '_kernel', return_value=self.api)
        self.api.CreateJobObjectW.return_value = JOB
        self.api.InitializeProcThreadAttributeList.side_effect = self.size
        self.api.CreateProcessW.side_effect = self.create
        self.api.IsProcessInJob.side_effect = lambda handle, job, flag: setattr(flag._obj, 'value', 1) or 1
        self.api.WaitForSingleObject.return_value = 0
        replace(win, '_available', side_effect=self.respond)
        self.requests = []
        self.pending = b''
        self.status = 200
        self.config = self.home / 'export.json'
        self.config.write_text(json.dumps(developer_export._playwright_settings(PROXY, [OWNER]), indent=2) + '\n')
        self.rules = self.home / 'robots.json'
        self.rules.write_text(json.dumps(dict(origin='https://' + OWNER,
            robots_txt='User-agent: *\nDisallow: /\nAllow: /probe$')))
        self.meter = replace(mcp_playwright.DesktopSession, '_post', side_effect=self.measure)
        self.fallback = replace(subprocess, 'Popen', side_effect=AssertionError)

    def measure(self, endpoint, body):
        self.assertEqual(endpoint, '/api/developer-export')
        self.assertEqual(body['action'], 'playwright-meter')
        return dict(routed=False, port=23456, revision='a' * 64, content=self.config.read_text(),
                    limit_bytes=1000, remaining_bytes=900 if len(self.requests) == 4 else 1000)

    @staticmethod
    def size(attrs, count, flags, result):
        result._obj.value = 128
        return attrs is not None

    def create(self, exe, command, process, thread, inherit, flags, env, cwd, startup, info):
        self.root = Path(cwd)
        self.assertEqual(self.folder.call_args.args[0], self.root)
        self.assertEqual(exe, str(self.prefix / 'node.exe'))
        self.assertEqual(command.value, subprocess.list2cmdline([
            exe, self.package / 'cli.js', '--isolated', '--proxy-server', PROXY, '--allowed-origins',
            'https://' + OWNER, '--browser', 'chrome', '--headless', '--no-webmcp', '--snapshot-mode',
            'none', '--timeout-navigation', '10000', '--config', 'settings.json', '--init-page', 'gate.cjs']))
        self.assertEqual(env[:].split('\0')[:-2], [
            f'{key}={Path("Windows") if key == "SystemRoot" else cwd}'
            for key in ['APPDATA', 'HOME', 'LOCALAPPDATA', 'SystemRoot', 'TEMP', 'TMP', 'USERPROFILE']])
        self.assertEqual((flags, inherit), (0x08080400, True))
        opts = startup._obj
        handles = [opts.stdin, opts.stdout, opts.stderr]
        self.assertEqual(len(set(handles)), 3)
        self.assertEqual([(call.args[2], list(call.args[3]))
                          for call in self.api.UpdateProcThreadAttribute.call_args_list],
                         [(0x2000D, [JOB]), (0x20002, handles)])
        self.assertEqual(self.api.SetInformationJobObject.call_args.args[2]._obj.flags, 0x2000)
        settings = stdio._settings()
        settings['browser']['launchOptions']['executablePath'] = str(
            self.programs / 'Google/Chrome/Application/chrome.exe')
        self.assertEqual(json.loads((self.root / 'settings.json').read_text()), settings)
        self.assertEqual((self.root / 'gate.cjs').read_text(), stdio._GATE)
        self.assertEqual(json.loads((self.root / 'target.json').read_text()), 'https://' + OWNER + '/probe')
        self.reader, self.writer = os.dup(opts.stdin), os.dup(opts.stdout)
        self.addCleanup(os.close, self.reader)
        self.addCleanup(os.close, self.writer)
        os.set_blocking(self.reader, False)
        info._obj.process, info._obj.thread, info._obj.pid = 101, 102, 103
        return 1

    def respond(self, fd):
        if not self.pending:
            self.requests.extend(json.loads(line) for line in os.read(self.reader, 16384).splitlines())
            request = self.requests[-1]
            number = request['id']
            if number == 1:
                result = dict(protocolVersion='2025-06-18',
                              serverInfo=dict(name='Playwright', version='1.66.0-alpha-2026-11-18'))
            else:
                result = dict(content=[dict(text='sensitive page text')], isError=self.status >= 300 and number == 3)
                if number == 2:
                    (self.root / 'ready').write_text('1')
                else:
                    self.assertEqual(self.meter.call_count, 2)
                    (self.root / 'status').write_text(str(self.status))
            self.pending = json.dumps(dict(id=number, jsonrpc='2.0', result=result)).encode() + b'\n'
        part, self.pending = self.pending[:47], self.pending[47:]
        return os.write(self.writer, part)

    def probe(self, path='/probe'):
        session = json.dumps(dict(api_port=12345, api_token=TOKEN, access_id='acc_' + '1' * 24))
        output = io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO(session)), redirect_stdout(output):
            code = mcp_playwright.main(['--config', str(self.config), '--confirm-owner', OWNER,
                                        '--path', path, '--robots', str(self.rules), '--mcp-stdio'])
        result = json.loads(output.getvalue())
        self.assertEqual(code, 0 if result['ok'] else 1)
        for marker in (TOKEN, OWNER, 'sensitive page text', str(self.home)):
            self.assertNotIn(marker, output.getvalue())
        self.assertFalse(list(self.home.glob('pwb-mcp-*')))
        self.fallback.assert_not_called()
        return result

    def test_owner_cli_one_navigation_and_charge(self):
        with patch.dict(os.environ, NODE_OPTIONS='--require=evil', PLAYWRIGHT_MCP_CONFIG='unsafe.json'):
            self.assertEqual(self.probe(), dict(ok=True, http_status=200, transport='stdio', playwright_mcp='0.0.86',
                                                measured_bytes=100, limit_bytes=1000, remaining_bytes=900))
        self.assertEqual(self.pin.call_count, len(stdio._PINNED) + 2)
        self.assertEqual([r['method'] for r in self.requests],
                         ['initialize', 'notifications/initialized', 'tools/call', 'tools/call'])
        self.assertEqual([r['params'] for r in self.requests[2:]], [
            dict(name='browser_tabs', arguments=dict(action='list')),
            dict(name='browser_navigate', arguments=dict(url='https://' + OWNER + '/probe'))])
        self.assertEqual([call.args[0] for call in self.api.CloseHandle.call_args_list], [102, JOB, 101])
        self.api.QueryInformationJobObject.assert_called_once()

    def test_redirect_is_final(self):
        self.status = 302
        report = self.probe()
        self.assertFalse(report['ok'])
        self.assertEqual(report['http_status'], 302)
        self.assertEqual(len(self.requests), 4)

    def test_tampering_and_unapproved_path_do_not_launch(self):
        self.assertEqual(self.probe('/other')['error'], 'robots_refused')
        for name in stdio._PINNED:
            file = self.package / name
            file.write_bytes(b'changed')
            self.assertEqual(self.probe()['error'], 'mcp_version_refused')
            file.write_bytes(name.encode())
        self.config.write_text(self.config.read_text().replace('playwright-mcp', 'cmd.exe'))
        self.assertEqual(self.probe()['error'], 'personal_route_changed')
        self.api.CreateJobObjectW.assert_not_called()

    def test_no_elevation_or_unprotected_storage(self):
        self.identity.side_effect = win.VpnError('ordinary_user_required')
        self.assertEqual(self.probe()['error'], 'mcp_installation_refused')
        self.identity.side_effect = None
        self.acls.return_value = False
        self.assertEqual(self.probe()['error'], 'mcp_installation_refused')
        self.acls.return_value = True
        self.folder.side_effect = win.dns_lab_windows.lab.LabInputError('unsafe_storage')
        self.assertEqual(self.probe()['error'], 'mcp_installation_refused')
        self.api.CreateJobObjectW.assert_not_called()

    def test_job_assignment_failure_sends_no_rpc(self):
        self.api.IsProcessInJob.side_effect = None
        self.assertEqual(self.probe()['error'], 'mcp_unavailable')
        self.assertEqual(os.read(self.reader, 1), b'')
        self.assertEqual([call.args[0] for call in self.api.CloseHandle.call_args_list], [102, JOB, 101])

    def test_shutdown_timeout_closes_job_before_publishing_result(self):
        self.api.WaitForSingleObject.side_effect = [258, 0]
        self.assertEqual(self.probe()['error'], 'mcp_shutdown_timeout')
        self.assertEqual(self.meter.call_count, 2)
        self.assertEqual([call.args[0] for call in self.api.CloseHandle.call_args_list], [102, JOB, 101])
