"""The connection of "Open internet" in the menu of the computer. Simulated application, nothing is connected."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import desktop, i18n, platform_tray
from proxy_workbench.unblock import service
from tests.offline_guard import offline_network
from tests.test_unblock_service import Case, link, until


START, STOP = 'open-internet-start', 'open-internet-stop'


class MenuTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
        self.enterContext(patch.object(desktop, 'autostart_status')).return_value.as_dict.return_value = {}
        self.enterContext(patch.object(desktop.DesktopHost, 'describe_vault', return_value={}))
        self.enterContext(patch.object(desktop, 'journal'))
        self.browser = self.enterContext(patch('webbrowser.open'))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.panel = SimpleNamespace(brief=lambda: self.state, switch=Mock(return_value=dict(ok=True)))
        self.host = desktop.DesktopHost(desktop.Layout(root, root, root, 'checkout', root, 'fixture'), tray=False)
        self.host.app = SimpleNamespace(state=lambda: {}, _unblock=self.panel)
        self.host.url = 'http://127.0.0.1:1/'
        self.tell('stopped')

    def tell(self, phase, **fields):
        self.state = dict(dict(phase=phase, stopping=False, failed=False, ready=True), **fields)

    def shown(self):
        """The menu as the tray of Windows and Linux draws it, without the lines about something else."""
        return [(row['label'], row['action'] if row['enabled'] else '')
                for row in platform_tray.normalize_menu(self.host.status()['menu'])
                if 'internet' in row['label'].lower() or 'connect' in row['label'].lower()]

    def test_the_menu_follows_the_connection(self):
        self.assertEqual(self.shown(), [('Connect to the open internet', START)])
        self.tell('stopped', failed=True)
        self.assertEqual(self.shown()[0], ('Could not connect. The interface tells why.', ''))
        for phase, text in (('checking', 'looking for a working way…'), ('connected', 'connected'),
                            ('reconnecting', 'connection lost, restoring…'), ('blocked', 'connection lost, restoring…')):
            self.tell(phase)
            self.assertEqual(self.shown(), [('Open internet: ' + text, ''), ('Disconnect from the open internet', STOP)])
        self.tell('connected', stopping=True)
        self.assertEqual(self.shown(), [('Open internet: disconnecting…', '')])
        self.tell('stopped', ready=False)               # Nobody has asked for it yet.
        self.assertEqual(self.shown(), [])

    def test_a_click_works_once_and_an_old_menu_changes_nothing(self):
        self.host.handle(dict(action=START))
        self.panel.switch.assert_called_once_with(True)
        self.host.handle(dict(action=STOP))
        self.tell('connected')
        self.host.handle(dict(action=START))
        self.assertEqual(self.panel.switch.call_count, 1)
        self.host.handle(dict(action=STOP))
        self.panel.switch.assert_called_with(False)
        self.browser.assert_not_called()

    def test_a_refusal_opens_the_page_with_the_reason(self):
        self.panel.switch.return_value = dict(ok=False, code='core_missing')
        self.host.handle(dict(action=START))
        self.browser.assert_called_once_with('http://127.0.0.1:1/#unblock')


class PanelTests(Case):
    def test_one_click_connects_as_the_last_time(self):
        panel = service.Panel(SimpleNamespace(app=SimpleNamespace()))
        self.assertIsNone(panel.brief())
        panel.service = self.service
        self.assertEqual(panel.brief(), dict(phase='stopped', stopping=False, failed=False, ready=False))
        self.assertEqual(panel.switch(True)['code'], 'invalid_domain')
        self.ok('add', text=link('One'))
        self.ok('save_options', system_proxy=False)
        self.assertTrue(panel.brief()['ready'])
        self.assertTrue(panel.switch(True)['ok'])
        until(lambda: panel.brief()['phase'] == 'connected')
        self.assertNotIn('One', json.dumps(panel.brief()))
        self.assertTrue(panel.switch(False)['ok'])
        until(lambda: panel.brief()['phase'] == 'stopped')
