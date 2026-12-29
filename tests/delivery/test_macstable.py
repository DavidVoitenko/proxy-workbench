"""The published shell command with a local release, fake application and fake alert."""
import plistlib
import sys
import unittest

from . import test_one_command as fixture


@unittest.skipUnless(sys.platform == 'darwin', 'macOS archive tools')
class MacInstall(unittest.TestCase):
    def setUp(self):
        self.shell = fixture.Shell()
        self.addCleanup(self.shell.doCleanups)
        self.shell.setUp()
        self.env, self.root, self.home = self.shell.env, self.shell.root, self.shell.home
        self.command, self.invoke = self.shell.command, self.shell.invoke
        self.env.update(SYSTEM='Darwin', CPU='x86_64')
        self.bin = self.shell.bin = self.home / 'Applications'
        self.app = self.bin / 'Proxy Workbench.app'
        self.alert = self.root / 'message'
        self.shell.script = self.shell.script.replace('/usr/bin/osascript', 'fake-alert')
        # Never look at the real Applications folder of this Mac.
        self.system_copy = self.root / 'system/Proxy Workbench.app'
        self.shell.script = self.shell.script.replace('/Applications/Proxy Workbench.app', str(self.system_copy))
        self.command('fake-alert', 'printf "%s\\n" "$@" > "$TMPDIR/message"')
        self.command('ditto', 'printf "%s\\n" "$@" >> "$TMPDIR/extract"\nexec /usr/bin/ditto "$@"')

    def offer(self, arch='x86_64'):
        self.shell.publish(f'proxy-workbench-{fixture.VERSION}-macos-{arch}.zip', fixture.mac_archive(arch))

    def test_bad_checksum_stops_before_extraction_then_only_new_zip_is_unpacked(self):
        self.offer('arm64')
        self.shell.files[self.shell.asset] += b'changed'
        self.assertIn('checksum does not match', self.invoke(error=True, ROSETTA='1'))
        trace = self.root / 'extract'
        self.assertFalse(trace.exists())
        self.assertFalse(self.alert.exists())
        self.offer('arm64')
        self.invoke(ROSETTA='1')
        self.offer()
        self.invoke()
        self.assertEqual(trace.read_text().splitlines().count('--noqtn'), 2)
        self.assertNotIn(str(self.app), trace.read_text())
        self.assertNotIn('xattr ', self.shell.script)
        self.assertIn('--max-filesize', self.shell.script)
        self.assertIn('--max-time', self.shell.script)
        self.invoke('--uninstall')
        self.assertFalse(self.app.exists())

    def test_blocked_start_preserves_previous_app_and_explains_manual_route(self):
        self.offer()
        self.invoke()
        path = self.app / 'Contents/MacOS/Proxy Workbench'
        old = path.read_bytes()
        self.command('stand-in', 'exit 126')
        for lang, link in [('ru', 'download-warnings.ru.html'), ('en', 'download-warnings.html')]:
            self.assertIn(link, self.invoke(error=True, LANG=lang))
            self.assertIn(link, self.alert.read_text())
            self.assertEqual(path.read_bytes(), old)
            self.assertFalse(list(self.bin.glob('.pw-install.*')))

    def test_a_second_copy_from_a_dmg_is_named_and_left_alone(self):
        self.assertIn('installed nothing here', self.invoke('--uninstall'))
        self.offer()
        self.assertNotIn('second copy', self.invoke())
        contents = self.system_copy / 'Contents'
        contents.mkdir(parents=True)
        (contents / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': 'org.proxyworkbench.app'}))
        self.assertIn('There is a second copy in /Applications', self.invoke())
        for lang, words in (('en', 'did not come from this command'), ('ru', 'поставлена не этой командой')):
            self.assertIn(words, self.invoke('--uninstall', LANG=lang))         # First ours goes, then nothing of ours is there.
            self.assertFalse(self.app.exists())
            self.assertTrue(contents.is_dir())

    def test_a_symlink_in_applications_is_not_reported_as_a_second_copy(self):
        self.offer()
        self.system_copy.parent.mkdir(parents=True, exist_ok=True)
        self.system_copy.symlink_to(self.app)
        self.assertNotIn('second copy', self.invoke())
        self.assertNotIn('did not come from this command', self.invoke('--uninstall'))

    def test_a_link_to_another_applications_folder_is_not_an_install_location(self):
        self.offer()
        self.bin.symlink_to(self.root, target_is_directory=True)
        self.invoke(error=True)
        self.assertFalse(self.app.exists())
        self.assertFalse(self.shell.requests)
