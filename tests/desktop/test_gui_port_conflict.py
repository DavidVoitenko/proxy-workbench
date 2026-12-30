"""Startup port choices without real desktop dialogs, processes or fixed binds."""
from contextlib import redirect_stderr, redirect_stdout
import errno
import io
import json
import os
import socket
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.desktop import host as desktop
from proxy_workbench.web import app as gui
from proxy_workbench.base import i18n
from tests.support import web_support as ws


PORT = 18293
CHOSEN = 18372


class GuiPortConflictTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(os.umask, os.umask(0o077))
        self.output = io.StringIO()
        self.enterContext(redirect_stdout(self.output))
        self.enterContext(redirect_stderr(self.output))
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.browser = self.enterContext(patch.object(gui.webbrowser, 'open'))
        self.dialog = self.enterContext(patch.object(desktop, 'choose_gui_port'))
        self.marker = self.home / 'gui-address.json'

    def launch(self, *args, port=PORT):
        return __main__.main(['gui', '--data', str(self.home), '--port', str(port),
                              '--no-api', '--no-gateway', *args])

    def test_explicit_retry_then_free_updates_address_and_uses_winning_server_only(self):
        self.dialog.side_effect = ['retry','free']
        winner = SimpleNamespace(server_port=CHOSEN, serve_forever=Mock(), server_close=Mock(), app=Mock())
        failures = [OSError(errno.EADDRINUSE, 'private details'), OSError(10048, 'Windows'), winner]
        host = SimpleNamespace(adopt=Mock(), speak=Mock())
        with patch.object(gui, 'make_server', side_effect=failures) as make, desktop.DesktopHost.gui_handle(host):
            self.launch()
        host.adopt.assert_called_once_with(winner)
        self.assertEqual([call.args[1] for call in make.call_args_list], [PORT,PORT,0])
        self.assertEqual(self.dialog.call_count, 2)
        for call in self.dialog.call_args_list:
            self.assertIn(f'--port {PORT}',call.args[0])
            self.assertIn('--port 0',call.args[0])
            self.assertNotIn('private details',call.args[0])
        self.browser.assert_called_once_with(f'http://127.0.0.1:{CHOSEN}/')
        saved = json.loads(self.marker.read_text())
        self.assertEqual(saved, dict(port=CHOSEN, instance=winner.gui_instance))
        self.assertRegex(saved['instance'], '^[a-f0-9]{32}$')
        winner.serve_forever.assert_called_once_with()
        winner.server_close.assert_called_once_with()

    def test_cancel_does_not_open_another_port_or_contact_a_stale_address(self):
        stale = json.dumps(dict(port=PORT, instance='a'*32))
        self.marker.write_text(stale)
        self.dialog.return_value = 'cancel'
        with patch.object(gui, 'make_server', side_effect=OSError(errno.EADDRINUSE,'busy')) as make, \
                patch.object(httpx, 'head', side_effect=AssertionError('unexpected probe')), \
                patch.object(httpx, 'get', side_effect=AssertionError('unexpected request')):
            self.launch()
        self.assertEqual(make.call_count,1)
        self.browser.assert_not_called()
        self.assertEqual(self.marker.read_text(),stale)

    def test_no_browser_or_no_native_dialog_gives_the_exact_port_and_both_choices(self):
        self.dialog.return_value = None
        with patch.object(gui, 'make_server', side_effect=OSError(errno.EADDRINUSE,'busy')):
            for flags in (['--no-browser'], []):
                with self.assertRaises(SystemExit) as caught:
                    self.launch(*flags)
                message = str(caught.exception)
                self.assertIn('in use',message)
                self.assertIn(f'--port {PORT}',message)
                self.assertIn('--port 0',message)
        self.dialog.assert_called_once()
        self.browser.assert_not_called()

    def test_zero_denied_and_invalid_ports_do_not_suggest_a_conflicting_fixed_port(self):
        with patch.object(gui, 'make_server', side_effect=OSError(errno.EADDRINUSE,'busy')):
            with self.assertRaisesRegex(SystemExit,'could not allocate'):
                self.launch(port=0)
        with patch.object(gui, 'make_server', side_effect=PermissionError('private path')):
            with self.assertRaises(SystemExit) as denied:
                self.launch()
            self.assertIn('permission', str(denied.exception))
            self.assertNotIn('in use', str(denied.exception))
            self.assertNotIn('private path', str(denied.exception))
        with patch.object(gui, 'make_server') as make:
            for port in (-1, 65536):
                with self.assertRaises(SystemExit) as error:
                    self.launch(port=port)
                self.assertEqual(error.exception.code, 2)
            make.assert_not_called()
        self.dialog.assert_not_called()

    def test_next_start_returns_to_the_same_address_only_while_it_is_free(self):
        # The browser keeps the language, the theme and the start page for one address.
        winner = SimpleNamespace(server_port=CHOSEN, serve_forever=Mock(), server_close=Mock(), app=Mock())
        self.marker.write_text(json.dumps(dict(port=CHOSEN, instance='a'*32)))
        with patch.object(gui, 'make_server', return_value=winner) as make:
            self.launch('--no-browser', port=0)
            self.launch('--no-browser')
        self.assertEqual([call.args[1] for call in make.call_args_list], [CHOSEN, PORT])
        self.marker.write_text(json.dumps(dict(port=CHOSEN, instance='a'*32)))
        with patch.object(gui, 'make_server', side_effect=[OSError(errno.EADDRINUSE, 'busy'), winner]) as make:
            self.launch('--no-browser', port=0)
        self.assertEqual([call.args[1] for call in make.call_args_list], [CHOSEN, 0])
        for text in ('', '[]', '{"port": true}', '{"port": 80}', '{"port": 70000}'):
            with self.subTest(marker=text), patch.object(gui, 'make_server', return_value=winner) as make:
                self.marker.write_text(text)
                self.launch('--no-browser', port=0)
                self.assertEqual([call.args[1] for call in make.call_args_list], [0])
        self.dialog.assert_not_called()

    def test_only_the_lock_holder_with_a_matching_public_instance_is_reused(self):
        # The only real HTTP server is an ephemeral, loopback-only test fixture.
        fixture = ws.ServerFixture(self.home)
        self.addCleanup(fixture.close)
        fixture.server.gui_instance = 'c'*32
        port = fixture.server.server_port
        url = f'http://127.0.0.1:{port}/'
        reply = httpx.head(url, trust_env=False)
        self.assertEqual(reply.headers['X-Workbench-Instance'],fixture.server.gui_instance)
        self.assertNotIn(fixture.app.token,str(reply.headers))
        denied = fixture.client.get('/api/state',headers={'X-Workbench-Token':fixture.server.gui_instance})
        self.assertEqual(denied.status_code,403)
        with patch.object(gui,'make_server',side_effect=OSError(errno.EADDRINUSE,'busy')):
            for instance in (None,'d'*32):
                self.marker.write_text(json.dumps(dict(port=port,instance=instance)))
                with self.assertRaisesRegex(SystemExit, 'already running but does not answer'):
                    self.launch()
                self.browser.assert_not_called()
            self.marker.write_text(json.dumps(dict(port=port,instance=fixture.server.gui_instance)))
            self.launch()
        self.browser.assert_called_once_with(url)
        self.dialog.assert_not_called()

    def test_fixed_windows_port_is_exclusive_before_bind_and_access_denied_is_not_misreported(self):
        denial = PermissionError('synthetic access denial')
        denial.winerror = 10013
        listener = Mock()
        listener.server_bind.side_effect = denial
        with patch.object(gui, '_GuiHTTPServer', return_value=listener), \
                patch.object(gui, 'sys', SimpleNamespace(platform='win32')), \
                patch.object(socket, 'SO_EXCLUSIVEADDRUSE', 1002, create=True):
            with self.assertRaisesRegex(SystemExit, f'denied access to interface port {PORT}'):
                self.launch('--no-browser')
        self.assertFalse(listener.allow_reuse_address)
        listener.socket.setsockopt.assert_called_once_with(socket.SOL_SOCKET, 1002, 1)
        listener.server_activate.assert_not_called()
        listener.server_close.assert_called_once_with()

    def test_marker_write_failure_closes_the_server_without_opening_a_browser(self):
        winner = SimpleNamespace(server_port=CHOSEN, serve_forever=Mock(), server_close=Mock(), app=Mock())
        with patch.object(gui, 'make_server', return_value=winner), \
                patch.object(gui.core,'atomic',side_effect=PermissionError('private path')):
            with self.assertRaisesRegex(SystemExit,'data folder'):
                self.launch()
        winner.app.close.assert_called_once_with()
        winner.server_close.assert_called_once_with()
        winner.serve_forever.assert_not_called()
        self.browser.assert_not_called()

    def test_desktop_fallback_never_opens_an_unverified_address(self):
        host = SimpleNamespace(layout=SimpleNamespace(data=self.home), argv=[], background=False,
                               running_instance=lambda:None, lock=SimpleNamespace(denied=False), open_interface=Mock())
        self.marker.write_text(json.dumps(dict(port=PORT, instance='f'*32)))
        with patch.object(desktop,'interface_holder',return_value=True), \
                patch.object(httpx,'head',return_value=httpx.Response(200,headers={'Server':'Proxy Workbench'})) as head:
            self.assertEqual(desktop.DesktopHost.defer_to_interface(host),2)
            with patch.object(desktop, 'START_WAIT_S', 0):
                self.assertEqual(desktop.DesktopHost.forward(host),2)
            self.assertFalse(head.call_args.kwargs['follow_redirects'])
            self.assertFalse(head.call_args.kwargs['trust_env'])
            self.assertEqual(head.call_args.args[0],f'http://127.0.0.1:{PORT}/')
        host.open_interface.assert_not_called()


class NativeChoiceTests(unittest.TestCase):
    def test_windows_uses_explicit_cancel_try_again_and_continue_actions(self):
        box = Mock()
        fake = SimpleNamespace(windll=SimpleNamespace(user32=SimpleNamespace(MessageBoxW=box)))
        with patch.object(desktop,'sys',SimpleNamespace(platform='win32')),patch.dict(sys.modules,ctypes=fake):
            for result, expected in ((2,'cancel'), (10,'retry'), (11,'free'), (0,None)):
                box.return_value = result
                self.assertEqual(desktop.choose_gui_port('busy'),expected)
            self.assertEqual(box.call_args.args[-1],0x36)

    def test_apple_and_linux_choices_and_missing_dialog_are_simulated(self):
        with patch.object(i18n,'LANG','en'), patch.dict(os.environ,DISPLAY=':mock'), \
                patch.object(desktop.subprocess,'run') as invoke:
            for platform in ('darwin','linux'):
                with patch.object(desktop,'sys',SimpleNamespace(platform=platform)):
                    for answer, expected in (('Retry','retry'),('Choose an available port','free'),('Cancel','cancel')):
                        invoke.return_value = SimpleNamespace(returncode=0,stdout=answer+'\n')
                        self.assertEqual(desktop.choose_gui_port('busy'),expected)
                        self.assertIn('busy', ' '.join(invoke.call_args.args[0]))
                    invoke.side_effect = FileNotFoundError()
                    self.assertIsNone(desktop.choose_gui_port('busy'))
                    invoke.side_effect = None
