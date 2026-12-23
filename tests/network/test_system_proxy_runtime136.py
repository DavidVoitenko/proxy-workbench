"""Owner-only desktop route using disposable settings and loopback fixtures."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime
from proxy_workbench.vpn import wake as vpn_wake
from tests.network import test_system_proxy as model, test_system_proxy_gateway136 as listener
from tests.support import web_support


def wait(manager, state):
    until = time.monotonic() + 4
    while manager.status()['state'] != state:
        if time.monotonic() >= until:
            raise AssertionError(manager.status())
        time.sleep(0.01)


class DesktopRoute(unittest.TestCase):
    path = '/api/system-proxy'

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.home / 'owner' / 'system-proxy'
        self.ops = model.FakeOperations(sp.MacOS)
        self.original = self.ops.state
        self.enterContext(patch.object(runtime, 'default_dir', return_value=self.folder))
        self.enterContext(patch.object(runtime, 'native', return_value=(sp.MacOS, self.ops)))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='1'))
        self.choice = SimpleNamespace(port=model.PORT, personal=True, probe=lambda p: model.HEALTHY)
        self.choose = self.enterContext(patch.object(runtime, 'select', return_value=self.choice))
        self.server = web_support.ServerFixture(self.home / 'db')
        self.addCleanup(self.server.close)
        self.app, self.client = self.server.app, self.server.client
        self.manager = self.app.system_proxy

    def send(self, action, code=200, **args):
        reply = self.client.post(self.path, json=dict(action=action, **args))
        self.assertEqual(reply.status_code, code, reply.text)
        self.assertNotIn('office.invalid', reply.text)
        return reply.json()

    def request(self):
        offer = self.send('prepare', allow_public=False)
        self.assertEqual(offer['port'], model.PORT)
        self.assertNotIn('review', self.send('status'))
        return dict(confirm=True, review=offer['review'], allow_public=False)

    def test_access_and_strict_payloads(self):
        self.assertIn('/system-proxy.js', self.client.get('/').text)
        self.assertEqual(self.client.post(self.path, headers={'X-Workbench-Token':'wrong'},
                                          json={'action':'status'}).status_code, 403)
        self.assertEqual(self.client.post(self.path + '?extra', json={'action':'status'}).status_code, 400)
        self.assertEqual(self.client.post(self.path, content=b'{"action":"stop","action":"recover"}',
                                          headers={'Content-Type':'application/json'}).status_code, 400)
        self.send('start', 400, confirm=True, port=8899)
        self.send('prepare', 400, allow_public=1)
        self.send('recover', 400, confirm=1)
        self.assertFalse(self.ops.writes)
        self.assertFalse(self.folder.exists())
        with patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='0'):
            self.assertIsNone(runtime.configured(self.app))
        with patch.object(self.app, 'system_proxy', None):
            self.send('status', 404)
            self.assertNotIn('/system-proxy.js', self.client.get('/').text)

    def test_approval_is_short_lived_and_bound_to_selection(self):
        data = self.request()
        self.send('start', 409, **(data | dict(allow_public=True)))
        self.send('start', 409, **data)
        old = self.request()
        with patch.object(runtime, 'time', SimpleNamespace(monotonic=lambda: float('inf'))):
            self.send('start', 409, **old)
        self.assertFalse(self.ops.writes)
        current = self.request()
        self.choice.probe = lambda port: None
        self.send('start', **current)
        wait(self.manager, 'error')
        self.assertEqual(self.send('status')['code'], 'gateway_unavailable')
        self.assertFalse(self.ops.writes)

    def test_active_verified_before_tray_stop_sleep_and_close(self):
        for reason in ('tray', 'sleep', 'close'):
            self.send('start', **self.request())
            wait(self.manager, 'active')
            status = self.app.state()['system_proxy']
            self.assertEqual((status['state'], status['port'], status['personal']), ('active', model.PORT, True))
            self.assertEqual(self.ops.state.fields, sp.MacOS.target(model.PORT))
            if reason == 'tray':
                self.app.system_proxy_action({'action':'stop'})
            elif reason == 'sleep':
                vpn_wake.interrupt(self.app, 'sleep')
            else:
                self.manager.close()
            wait(self.manager, 'off')
            self.assertEqual(self.ops.state, self.original)
            self.assertFalse(self.manager.switch.journal.exists())

    def test_a_session_of_another_part_of_the_application_is_not_a_failure(self):
        """The open-internet page has a manager of its own and shares the journal with the gateway page."""
        other = runtime.Manager(None, self.folder, sp.MacOS, self.ops)
        other._launch(self.choice)
        wait(other, 'active')
        self.assertTrue(self.manager.switch.journal.exists())
        status = self.send('status')
        self.assertEqual((status['state'], status['code'], status['available']), ('off', 'session_busy', False))
        self.send('prepare', 409, allow_public=False)
        # What is left after a failed restore does need the person.
        target, self.ops.state = self.ops.state, replace(self.ops.state, fields=sp.MacOS.target(model.PORT + 1))
        wait(other, 'recovery')
        self.assertEqual(self.send('status')['state'], 'recovery')
        self.ops.state = target
        self.send('recover', confirm=True)
        wait(self.manager, 'off')
        self.assertEqual(self.ops.state, self.original)
        self.assertNotIn(self.manager.switch.journal, runtime._working)

    def test_conflict_requires_explicit_recovery_even_after_restart(self):
        self.send('start', **self.request())
        wait(self.manager, 'active')
        target = self.ops.state
        self.ops.state = replace(target, fields=sp.MacOS.target(model.PORT + 1))
        self.send('stop')
        wait(self.manager, 'recovery')
        self.assertEqual(self.send('status')['code'], 'settings_changed')
        self.manager.close()
        with patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='0'):
            self.app.system_proxy = runtime.configured(self.app)
        self.assertEqual(self.send('status')['state'], 'recovery')
        self.send('prepare', 409, allow_public=False)
        self.send('recover', confirm=True)
        wait(self.app.system_proxy, 'recovery')
        self.assertEqual(len(self.ops.writes), 1)
        self.ops.state = target
        self.send('recover', confirm=True)
        wait(self.app.system_proxy, 'off')
        self.assertEqual(self.ops.state, self.original)
        self.assertFalse(self.send('status')['available'])


class OwnedGateway(unittest.TestCase):
    add = listener.GatewayProbe.add
    check = listener.GatewayProbe.check
    connect = listener.GatewayProbe.connect

    def test_real_listener_loss_restores_synthetic_settings(self):
        listener.GatewayProbe.setUp(self)
        self.connect()
        ops = model.FakeOperations(sp.Windows)
        before = ops.state
        manager = runtime.Manager(self.app, self.home / 'proxy', sp.Windows, ops)
        self.addCleanup(manager.close)
        offer = manager.action(dict(action='prepare', allow_public=False))
        self.assertEqual(offer['port'], self.listener.port)
        manager.action(dict(action='start', allow_public=False, review=offer['review'], confirm=True))
        wait(manager, 'active')
        self.listener.close()
        wait(manager, 'error')
        self.assertEqual(ops.state, before)
        self.assertEqual(manager.status()['code'], 'gateway_unavailable')
