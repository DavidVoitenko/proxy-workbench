"""Windows builds and the update of an open Desktop."""
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import commands, host, removal
from proxy_workbench.desktop.updates import self_install
from tests.project.test_package_files import packed_by


ROOT = Path(__file__).resolve().parents[2]


class WindowsSetup(unittest.TestCase):
    def test_removal_uses_the_same_profile_as_windows_proxy_recovery(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        user, other = root / 'Мой профиль', root / 'OneDrive' / 'Shell home'
        env = dict(USERPROFILE=str(user), HOME=str(other),
                   LOCALAPPDATA=str(user / 'Local'), APPDATA=str(user / 'Roaming'))
        layout = host.resolve_layout(env, platform='win32', frozen_=True, executable=root / 'gui.exe')
        note = Path('.proxy-workbench/system-proxy/fixture')
        for base in (user, other):
            (base / note).parent.mkdir(parents=True)
            (base / note).write_bytes(b'keep')
        pending = removal.places(layout, environ=env, platform='win32', waiting=('proxy',))
        self.assertEqual(removal.wipe(pending), [])
        self.assertTrue((user / note).exists())
        self.assertEqual(removal.wipe(removal.places(layout, environ=env, platform='win32')), [])
        self.assertFalse((user / note).exists())
        self.assertEqual((other / note).read_bytes(), b'keep')

    def test_both_executables_ship_every_script_loaded_by_the_page(self):
        page = (ROOT / 'proxy_workbench/ui/index.html').read_text(encoding='utf-8')
        scripts = re.findall(r'src="/([\w.-]+\.js)\b', page)
        self.assertIn('vault.js', scripts)
        for program in ('gui', 'cli'):
            with self.subTest(program=program):
                packed = packed_by('proxy-workbench-windows-' + program)
                self.assertEqual([name for name in scripts if 'proxy_workbench/ui/' + name not in packed], [])

    def test_only_a_confirmed_update_can_ask_the_host_to_quit(self):
        script = (ROOT / 'packaging/windows-installer.iss').read_text(encoding='utf-8')
        self.assertIn('CloseApplications=no', script.split('#ifdef CiFilesOnly')[0])
        prepare = script.split('function PrepareToInstall', 1)[1].split('\nend;', 1)[0]
        ask = prepare.index("""Exec(Helper, '--quit --for-setup "' + Gui + '"'""")
        for guard in ('if not ImageBusy(Gui) then exit', 'if not OrdinaryInstall then exit',
                      'if WizardSilent then', "'{param:PWBQUIT|0}') <> '1' then exit",
                      'MB_YESNO or MB_DEFBUTTON2) <> IDYES then exit', "ExtractTemporaryFile('{#AppCliExeName}')"):
            self.assertLess(prepare.index(guard), ask)
        self.assertIn('if not ImageBusy(Gui)', prepare[ask:])

    def test_setup_will_not_close_a_zip_copy_using_the_same_profile(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        installed, other = root / 'Моя программа.exe', root / 'ZIP.exe'
        installed.touch()
        other.touch()
        record = SimpleNamespace(pid=123, control='loopback', token='fixture')
        self.enterContext(patch.object(host, 'read_instance', return_value=record))
        request = self.enterContext(patch.object(host, 'control_request', return_value={'bye': True}))
        self.enterContext(patch.object(commands.desktop_control, 'wait_for_release', return_value=True))
        self.enterContext(patch('proxy_workbench.desktop.updates.self_update.wait_for_install'))
        for image in (None, (1234, str(other)), (1234, str(root / 'gone.exe'))):
            with self.subTest(image=image), patch.object(self_install, '_process', return_value=image):
                self.assertEqual(commands._quit_running(None, expected_program=installed), 2)
                request.assert_not_called()
        with patch.object(self_install, '_process', return_value=(1234, str(installed))):
            self.assertEqual(commands._quit_running(None, expected_program=installed, reason='uninstall'), 0)
        self.assertEqual(request.call_args.args[-1], dict(action='quit', reason='uninstall'))
