"""POST /api/unblock of the desktop page: who may call it, what it accepts and how it ends."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.desktop import host as desktop
from proxy_workbench.web import app as gui, panels as gui_panels
from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.service import service, jobs as service_jobs


KEY = 'ss://YWVzLTEyOC1nY206dmVyeS1zZWNyZXQ@192.0.2.1:443#Mine'
SECRET = 'YWVzLTEyOC1nY206dmVyeS1zZWNyZXQ'


class ApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name).resolve()
        self.server = gui.make_server(self.data)
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.app = self.server.app
        self.host = SimpleNamespace(server=self.server, app=self.app, _quitting=False)
        self.app._unblock = self.panel = service.Panel(self.host)
        # No request of a test may reach the real settings of this computer.
        self.panel.service.manager = runtime._Manager(None, self.data / 'proxy', None, None)
        self.closed = False

        def finish():
            self.server.shutdown()
            thread.join(5)
            if not self.closed:
                self.app.close()
            self.server.server_close()
        self.addCleanup(finish)
        self.origin = f'http://127.0.0.1:{self.server.server_port}'
        self.headers = {
            'Content-Type': 'application/json', 'Origin': self.origin, 'X-Workbench-Request': 'gui',
            'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty'}
        _, reply = self.send({}, path='/api/session')
        self.headers['X-Workbench-Session'] = reply['session']

    def send(self, body, *, path='/api/unblock', **changes):
        headers = {name: value for name, value in {**self.headers, **changes}.items() if value is not None}
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=20)
        try:
            connection.request('POST', path, body if type(body) is bytes else json.dumps(body), headers)
            reply = connection.getresponse()
            raw = reply.read()
        finally:
            connection.close()
        return reply.status, json.loads(raw) if raw[:1] == b'{' else raw

    def test_only_the_page_of_this_application_is_answered(self):
        request = {'action': 'state'}
        self.assertEqual(self.send(request)[0], 200)
        refused = (
            {'X-Workbench-Session': None}, {'X-Workbench-Session': '0' * 32 + '.' + '0' * 64},
            {'Origin': 'https://example.org'}, {'Origin': None}, {'Sec-Fetch-Site': 'cross-site'},
            {'X-Workbench-Request': None}, {'Host': 'example.org'},
            # The token of the application belongs to programs. This page needs a browser session.
            {'X-Workbench-Session': None, 'X-Workbench-Token': self.app.token})
        with mock.patch.object(self.panel.service, 'act') as act:
            for changes in refused:
                with self.subTest(changes=list(changes)):
                    self.assertEqual(self.send(request, **changes)[0], 403)
            act.assert_not_called()

    def test_the_menu_of_the_computer_learns_the_language_of_the_page(self):
        self.app._speak = mock.Mock()
        tab = self.headers['X-Workbench-Session'][:32]
        self.send({'action': 'state'}, **{'X-Workbench-Language': 'de'})
        self.app._speak.assert_called_once_with(tab, 'de')
        # Nobody without the session of a page has a say.
        self.send({'action': 'state'}, **{'X-Workbench-Language': 'fr', 'X-Workbench-Session': None})
        self.send({'action': 'state'}, **{'X-Workbench-Language': 'fr', 'Origin': 'https://example.org'})
        self.assertEqual(self.app._speak.call_count, 1)

    def test_it_exists_only_with_the_desktop_application(self):
        for change in (lambda: setattr(self.panel, 'closed', True), lambda: setattr(self.host, '_quitting', True),
                       lambda: setattr(self.host, 'server', None), lambda: setattr(self.app, '_unblock', None)):
            change()
            self.assertEqual(self.send({'action': 'state'}), (404, {'code': 'disabled'}))
            self.app._unblock, self.panel.closed = self.panel, False
            self.host._quitting, self.host.server = False, self.server

    def test_broken_requests_do_not_reach_the_service(self):
        with mock.patch.object(self.panel.service, 'act') as act:
            for body in (b'', b'[1]', b'{"action": "state", "action": "stop"}', b'{"action":'):
                self.assertEqual(self.send(body)[0], 400, body)
            self.assertEqual(self.send({'action': 'state'}, **{'Content-Type': 'text/plain'})[0], 400)
            self.assertEqual(self.send({'action': 'state'}, path='/api/unblock?x=1')[0], 400)
            act.assert_not_called()
        limit = gui_panels._OWNER_JSON_LIMITS['/api/unblock']
        with mock.patch.dict(gui_panels._OWNER_JSON_LIMITS, {'/api/unblock': 64}):
            self.assertEqual(self.send({'action': 'add', 'text': 'x' * 100})[0], 413)
        self.assertGreaterEqual(limit, 8 * 1024 * 1024)

    def test_a_key_goes_in_and_never_comes_back(self):
        status, reply = self.send({'action': 'add', 'text': KEY})
        self.assertEqual((status, reply['ok'], reply['added']), (200, True, 1))
        status, state = self.send({'action': 'state'})
        self.assertEqual(state['nodes'][0]['name'], 'Mine')
        self.assertNotIn(SECRET, json.dumps(state))
        self.assertNotIn('very-secret', json.dumps(state))
        self.assertEqual(self.send({'action': 'start'}), (200, dict(ok=False, code='core_missing')))
        self.assertEqual(self.send({'action': 'add', 'text': 'nonsense'})[1]['code'], 'invalid_link')

    def test_an_unexpected_error_stays_inside(self):
        with mock.patch.object(self.panel.service, 'state', side_effect=ValueError(KEY)), \
                self.assertLogs('proxy_workbench.unblock', 'WARNING') as logs:
            self.assertEqual(self.send({'action': 'state'}), (200, dict(ok=False, code='unavailable')))
        self.assertNotIn(SECRET, ''.join(logs.output))

    def test_a_long_job_does_not_hold_the_request(self):
        gate = threading.Event()

        @service_jobs.job('probe.long')
        async def probe(found, job):
            await service_jobs.blocking(gate.wait, 10)
            return dict(value=1)
        self.addCleanup(service_jobs.ACTIONS.pop, 'probe.long')
        begin = time.monotonic()
        _, reply = self.send({'action': 'probe.long'})
        self.assertLess(time.monotonic() - begin, 1)
        self.assertEqual(self.send({'action': 'state'})[1]['jobs'][-1]['state'], 'running')
        gate.set()
        while (row := self.send({'action': 'state'})[1]['jobs'][-1])['state'] == 'running':
            time.sleep(.02)
        self.assertEqual((row['id'], row['result']), (reply['job'], dict(value=1)))

    def test_closing_the_application_closes_the_service_first(self):
        order = []
        self.send({'action': 'state'})
        with mock.patch.object(self.panel.service, 'close', side_effect=lambda: order.append('service')), \
                mock.patch.object(self.app, 'system_proxy', mock.Mock(close=lambda: order.append('proxy'))):
            self.app.close()
        self.closed = True
        self.assertEqual(order, ['service', 'proxy'])
        self.panel.service.close()

    def test_the_desktop_host_creates_the_panel(self):
        host = desktop.DesktopHost(SimpleNamespace(data=self.data, portable=False), tray=False)
        self.assertFalse((self.data / 'unblock').exists())
        with mock.patch.object(service, 'Panel', return_value=self.panel) as made, \
                mock.patch.object(desktop, 'journal'):
            host.adopt(self.server)
        made.assert_called_once_with(host)
        self.assertIs(self.app._unblock, self.panel)
        # Nothing starts and nothing is written before the first request of the page.
        self.assertFalse((self.data / 'unblock').exists())


if __name__ == '__main__':
    unittest.main()
