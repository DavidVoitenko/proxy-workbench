# SPDX-License-Identifier: GPL-3.0-only
"""The walks on emulators that need no emulator to be wrong: the help without a network, and the app for another device."""
import hashlib
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
with patch.object(sys, 'path', [str(PHONE / 'tests/device')] + sys.path):
    import help_walk
    import leak_build
    import second


class Help(unittest.TestCase):
    def test_every_answer_has_words_and_a_button_that_the_walk_knows(self):
        steps = 0
        for seen in help_walk.ANDROID['see']:
            self.assertTrue(help_walk.say(seen['say']).strip())
            for net, step in (seen.get('net') or {'': seen.get('step')}).items():
                if step:
                    self.assertTrue(help_walk.labels(step), (seen['id'], net))
                    steps += 1
        self.assertGreaterEqual(steps, 9)

    def test_say_replaces_all_format_placeholders(self):
        with patch.dict(help_walk.TEXTS, {'tmp_fmt': 'Up to %1$d servers, %s left, %d ms, %2$s'}):
            self.assertEqual(help_walk.say('%tmp_fmt'), 'Up to … servers, … left, … ms, …')

    def test_it_runs_with_the_keys_on_a_television_and_with_a_finger_on_a_phone(self):
        workflow = (ROOT / '.github/workflows/android-tv.yml').read_text(encoding='utf-8')
        self.assertIn('''tests/device/help_walk.py packages/workbench-vpn-x86_64-test.apk "$SERIAL" ${{ matrix.device == 'pixel' && '--finger' || '' }}''', workflow)


class OtherDevice(unittest.TestCase):
    def test_each_folder_lies_in_its_own_way(self):
        files = second.answers(b'good' * 40, b'stranger', b'wrong')
        self.assertEqual(set(files), set(second.REFUSED) | {'good'})
        fits = {kind: hashlib.sha256(data).hexdigest().encode() in line for kind, (data, line) in files.items()}
        self.assertEqual(fits, {'missing': False, 'changed': False, 'broken': True, 'stranger': True, 'wrong': True, 'good': True})
        self.assertNotEqual(files['changed'][0], files['good'][0])
        for data, line in files.values():
            self.assertIn(line[64:], (b'', f'  {second.NAME}\n'.encode()))

    def test_the_answers_of_the_app_are_read(self):
        text = 'INSTRUMENTATION_RESULT: missing=mirrors_failed\nINSTRUMENTATION_RESULT: good=kept 0a\nINSTRUMENTATION_CODE: 0'
        self.assertEqual(second.results(text), {'missing': 'mirrors_failed', 'good': 'kept 0a'})
        check = (PHONE / 'tests/device/OtherCheck.java').read_text(encoding='utf-8')
        for kind in second.REFUSED:
            self.assertIn(f'"{kind}"', check)

    def test_the_words_that_the_walks_press_exist(self):
        for script in ('second', 'help_walk', 'home_network', 'talkback'):
            source = (PHONE / f'tests/device/{script}.py').read_text(encoding='utf-8')
            names = set(re.findall(r'(?:reach\([\w.]+, |wait\(|shown\(|chip\(giver, |tab\()"([^"]+)"', source))
            self.assertGreaterEqual(len(names), 3, script)
            for name in names:
                self.assertTrue(second.shown(name), f'{script}: {name}')
            russian = help_walk.TEXTS
            for name in re.findall(r'TEXTS\["(\w+)"\]', source):
                self.assertIn(name, russian, script)

    def test_every_test_package_has_its_classes_and_manifest(self):
        for test, classes in leak_build.TESTS.items():
            self.assertTrue((PHONE / f'tests/device/{test}.xml').is_file())
            for name in classes:
                self.assertTrue((PHONE / f'tests/device/{name}.java').is_file())
        workflow = (ROOT / '.github/workflows/android-tv.yml').read_text(encoding='utf-8')
        for word in ('--life', '--second', 'tests/device/second.py packages/second emulator-5556 emulator-5554'):
            self.assertIn(word, workflow)


if __name__ == '__main__':
    unittest.main()
