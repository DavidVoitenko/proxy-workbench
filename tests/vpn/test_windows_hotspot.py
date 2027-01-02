"""Desktop Internet actions against a simulated tethering manager and filtering engine."""
import hashlib
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.unblock.nodes.profile import Options
from proxy_workbench.unblock.service import actions, jobs, service
from proxy_workbench.vpn.windows import hotspot


GUID = 'c03ebeb3-71a7-4e8d-a5a2-f7181bc8497d'
BEFORE = dict(off=True, before='1' * 64, vpn=77, guid=GUID, wifi=[34, 52])


class Commands:
    def __init__(self, path):
        self.path = path
        self.ap = None
        self.calls = []
        self.before = dict(BEFORE)
        self.after = {}
        self.readback = None
        self.crash = False
        self.stopped = threading.Event()

    def __call__(self, op, **args):
        self.calls.append(op)
        if op == 'probe':
            return self.before
        if op == 'start':
            saved = json.loads(self.path.read_text())
            if saved != {**BEFORE, 'owner': hashlib.sha256(args['ssid'].encode()).hexdigest()}:
                raise AssertionError
            self.ap = dict(public=GUID, private=52, owner=args['owner'])
            if self.crash:
                raise SystemExit
        if op in ('start', 'check'):
            return {**self.ap, **self.after}
        if op == 'stop':
            self.stopped.set()
            if self.readback is not None:
                return self.readback
            if self.ap and args['owner'] != self.ap['owner']:
                return dict(problem='changed')
            self.ap = None
            return dict(off=True, before=BEFORE['before'])
        raise AssertionError(op)


class Desktop(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'windows-hotspot.json'
        self.commands = Commands(self.path)
        self.admin = self.enterContext(patch.object(hotspot.win, 'administrator', return_value=True))
        self.runner = self.enterContext(patch.object(hotspot.hotspot_winrt, 'run', side_effect=self.commands))
        self.platform = SimpleNamespace(platform='win32')
        self.enterContext(patch.object(hotspot, 'sys', self.platform))
        self.wall = self.enterContext(patch.object(hotspot, 'Wall')).return_value
        for method in ('protect', 'allow', 'close', 'remove'):
            getattr(self.wall, method).side_effect = lambda *args, name=method: self.commands.calls.append(name)
        self.session = SimpleNamespace(closes=True, _locked=True, _loaded=Options(tun=True, platform='windows'))
        self.connection = SimpleNamespace(session=self.session, steady=Mock(return_value=True), view=Mock(
            return_value=dict(phase='connected', device=True, way='key')))
        self.restart()

    def restart(self):
        loop = jobs.Loop()
        self.addCleanup(loop.close)
        self.service = SimpleNamespace(folder=self.path.parent, _life=threading.RLock(), _closed=False, tools={},
                                       connection=self.connection, shield=SimpleNamespace(shown=lambda row: row),
                                       open=Mock(), wake=Mock(), loop=loop, state=lambda: dict(tools={}))
        self.service.hold = lambda *args: service.Service.hold(self.service, *args)
        self.service.drop = lambda name: service.Service.drop(self.service, name)
        self.service.application = SimpleNamespace(_unblock=SimpleNamespace(service=self.service))

    def request(self, operation, **extra):
        action, fields = jobs.read(dict(action='winhot', operation=operation, **extra))
        return jobs.perform(self.service, action, fields)

    def test_only_the_local_desktop_can_change_sharing(self):
        self.assertTrue(jobs.ACTIONS['winhot'].local)
        for wrong in ('toggle', 'status', True, None, {}):
            with self.assertRaisesRegex(hotspot.UnblockError, 'invalid_request'):
                self.request(wrong)
        with self.assertRaisesRegex(hotspot.UnblockError, 'invalid_request'):
            self.request('start', adapter='Ethernet')
        self.platform.platform = 'linux'
        with self.assertRaisesRegex(hotspot.UnblockError, 'disabled'):
            self.request('start')
        self.platform.platform = 'win32'
        self.service.application = None
        with self.assertRaisesRegex(hotspot.UnblockError, 'disabled'):
            self.request('start')
        self.runner.assert_not_called()

    def test_no_change_until_the_press_and_exact_return(self):
        with patch.object(actions, 'sys', self.platform, create=True):
            self.assertEqual(hotspot.panel(self.service).view(), dict(status='off', running=False))
        self.admin.assert_not_called()
        self.assertFalse(self.path.exists())
        with self.assertNoLogs('proxy_workbench'):
            first = self.request('start')
            self.assertEqual(first['status'], 'on')
            self.assertEqual(self.commands.calls, ['probe', 'protect', 'start', 'allow'])
            self.assertRegex(first['ssid'], '^PWB-[0-9a-f]{10}$')
            self.assertRegex(first['password'], '^[a-zA-Z0-9_-]{20}$')
            self.assertEqual(self.request('start'), dict(status='on'))
            for value in (first['ssid'], first['password']):
                self.assertNotIn(value, self.path.read_text())
                self.assertNotIn(value, json.dumps(self.service.tools['winhot'].view()))
            self.assertEqual(self.request('stop')['status'], 'off')
            self.assertEqual(self.commands.calls[-3:], ['close', 'stop', 'remove'])
            self.assertFalse(self.path.exists())
            self.assertFalse(self.service.tools)
            self.assertIsNone(self.commands.ap)
            second = self.request('start')
            self.assertNotEqual(first['ssid'], second['ssid'])
            self.assertNotEqual(first['password'], second['password'])
            self.request('stop')

    def test_no_vpn_no_permission_and_invalid_adapter_never_write(self):
        self.connection.steady.return_value = False
        self.assertEqual(self.request('start')['status'], 'vpn')
        self.connection.steady.return_value = True
        self.admin.return_value = False
        self.assertEqual(self.request('start')['status'], 'admin')
        self.runner.assert_not_called()
        self.admin.return_value = True
        for problem in ('busy', 'unsupported', 'adapter', 'vpn'):
            self.commands.before = dict(problem=problem)
            self.assertEqual(self.request('start')['status'], problem)
        for changes in (dict(off=1), dict(wifi=[]), dict(wifi=[77]), dict(wifi=[True]), dict(vpn=-1),
                        dict(wifi=list(range(1, 10))), dict(guid='Wi-Fi'), dict(before=False)):
            self.commands.before = dict(BEFORE, **changes)
            self.assertEqual(self.request('start')['status'], 'adapter')
        self.assertEqual(set(self.commands.calls), {'probe'})
        self.assertFalse(self.path.exists())

    def test_tor_carries_no_questions_of_a_console(self):
        self.connection.view.return_value['current'] = dict(id='n2', tool='tor')
        self.assertIsNone(hotspot._protected(self.service))
        for current in (dict(id='n1', tool=None), None):
            self.connection.view.return_value['current'] = current
            self.assertIs(hotspot._protected(self.service), self.session)

    def test_no_split_connection_or_unproved_shield(self):
        for changes in (dict(mode='blocked'), dict(direct_apps=['game.exe']), dict(platform='linux'), dict(tun=False),
                        dict(desync_port=18080, fragment='record')):
            self.session._loaded = Options(**dict(dict(tun=True, platform='windows'), **changes))
            self.assertEqual(self.request('start')['status'], 'vpn')
        # In all-traffic mode without fragment, desync_port does nothing and must not block sharing.
        self.session._loaded = Options(tun=True, platform='windows', mode='all', desync_port=18080)
        self.assertIs(hotspot._protected(self.service), self.session)
        self.session._loaded = Options(tun=True, platform='windows')
        self.service.shield.shown = lambda row: dict(row, phase='checking')
        self.assertEqual(self.request('start')['status'], 'vpn')
        self.service.shield.shown = lambda row: row
        for field in ('closes', '_locked'):
            setattr(self.session, field, False)
            self.assertEqual(self.request('start')['status'], 'vpn')
            setattr(self.session, field, True)
        self.runner.assert_not_called()

    def test_neither_a_wrong_adapter_nor_a_wrong_owner_gets_a_permit_or_password(self):
        for change in (dict(public='Ethernet'), dict(private=35), dict(private=52.0), dict(owner='other')):
            self.commands.after = change
            self.assertEqual(self.request('start'), dict(status='failed'))
            self.assertFalse(self.path.exists())
            self.assertIsNone(self.commands.ap)
        self.wall.allow.assert_not_called()

    def test_durable_journal_first_or_no_change(self):
        with patch('proxy_workbench.integrations.dev.tool_files.write', side_effect=OSError):
            self.assertEqual(self.request('start'), dict(status='failed'))
        self.assertEqual(self.commands.calls, ['probe'])
        self.wall.protect.side_effect = OSError
        self.assertEqual(self.request('start'), dict(status='failed'))
        self.assertNotIn('start', self.commands.calls)
        self.assertFalse(self.path.exists())

    def test_disconnect_revokes_permission_even_when_stop_fails(self):
        self.request('start')
        self.commands.readback = dict(off=False)
        self.connection.steady.return_value = False
        self.service.tools['winhot'].refresh()
        self.assertTrue(self.commands.stopped.wait(5))
        self.assertLess(self.commands.calls.index('close'), self.commands.calls.index('stop'))
        self.wall.remove.assert_not_called()
        self.assertTrue(self.path.exists())
        self.commands.readback = None
        self.assertEqual(self.request('stop')['status'], 'off')
        self.assertFalse(self.path.exists())

    def test_crash_and_reboot_recover_without_a_vpn_or_a_new_start(self):
        for reboot in (False, True):
            self.commands.calls.clear()
            self.commands.stopped.clear()
            self.commands.crash = True
            with self.assertRaises(SystemExit):
                self.request('start')
            self.assertTrue(self.path.exists())
            if reboot:
                self.commands.ap = None
            self.restart()
            self.connection.steady.return_value = False
            spot = hotspot.panel(self.service)
            self.assertTrue(self.commands.stopped.wait(5))
            with spot.lock:
                self.assertEqual(spot.status, 'off')
            self.assertEqual(self.commands.calls, ['probe', 'protect', 'start', 'close', 'stop', 'remove'])
            self.assertFalse(self.path.exists())
            self.connection.steady.return_value = True

    def test_wrong_return_missing_privilege_and_retry(self):
        self.request('start')
        self.commands.readback = dict(off=True, before='2' * 64)
        self.assertEqual(self.request('stop')['status'], 'restore')
        self.assertEqual(self.request('start')['status'], 'restore')
        self.wall.remove.assert_not_called()
        self.assertTrue(self.path.exists())
        self.commands.readback = None
        self.admin.return_value = False
        self.assertEqual(self.request('stop')['status'], 'restore')
        self.admin.return_value = True
        self.wall.remove.side_effect = OSError
        self.assertEqual(self.request('stop')['status'], 'restore')
        self.assertTrue(self.path.exists())
        self.wall.remove.side_effect = None
        self.assertEqual(self.request('stop')['status'], 'off')
        self.assertFalse(self.path.exists())

    def test_damaged_journal_never_controls_windows(self):
        spot = hotspot.panel(self.service)
        for raw in ('{', '!' * 4096, '[]', json.dumps(dict(BEFORE, owner='shell', wifi=[True]), sort_keys=True)):
            self.path.write_text(raw)
            spot.stop()
            self.assertEqual(spot.status, 'restore')
            self.assertEqual(self.path.read_text(), raw)
        self.runner.assert_not_called()
        self.wall.remove.assert_not_called()
