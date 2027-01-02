"""The installer of Windows speaks the 24 languages of the application and never asks for one."""
from contextlib import redirect_stderr
import io
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import build_asset_wheel
    import build_windows
    import locale_coverage
    import verify_setup_languages
    import windows_languages as languages

from proxy_workbench.desktop import return_proxy

ISS = (ROOT / 'packaging/windows-installer.iss').read_text(encoding='utf-8')
CATALOGS = {code: values for code, (values, _) in locale_coverage.catalogs(include_partial=True).items()}


def read(path):
    """The sections of a message file."""
    text = path.read_text(encoding='utf-8-sig')
    sections, current = {}, None
    for line in text.splitlines():
        if re.fullmatch(r'\[\w+\]', line):
            current = sections.setdefault(line[1:-1], {})
        elif line and not line.startswith(';'):
            name, _, value = line.partition('=')
            if name in current:
                raise AssertionError(f'{path.name}: {name} twice')
            current[name] = value
    return sections


class OwnFiles(unittest.TestCase):
    def setUp(self):
        self.files = {path.stem: read(path) for path in sorted(languages.OWN.glob('*.isl'))}

    def test_every_language_of_the_application_has_messages(self):
        self.assertEqual({code for _, code, _ in languages.LANGUAGES}, set(locale_coverage.language_statuses()))
        own = {code for _, code, official in languages.LANGUAGES if not official}
        self.assertEqual(own, set(self.files))
        self.assertEqual(languages.LANGUAGES[0], ('en', 'en', 'Default.isl'))      # The first one is for all other computers.
        names = [name for name, _, _ in languages.LANGUAGES]
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertRegex(name, r'\A[a-z]+(?:_[a-z]+)?\Z')

    def test_all_have_the_same_messages_with_the_same_places(self):
        names = {code: {part: set(rows) for part, rows in found.items() if part != 'LangOptions'} for code, found in self.files.items()}
        first = names['id']
        self.assertGreater(len(first['Messages']), 55)
        self.assertEqual(first['CustomMessages'], {'AdditionalIcons', 'CreateDesktopIcon', 'LaunchProgram'})
        places = {}
        for code, found in self.files.items():
            with self.subTest(code=code):
                self.assertEqual(names[code], first)
                raw = (languages.OWN / f'{code}.isl').read_bytes()
                self.assertTrue(raw.startswith(b'\xef\xbb\xbf'))       # Without the mark the compiler reads an old code page.
                for part in ('Messages', 'CustomMessages'):
                    for name, text in found[part].items():
                        marks = sorted(re.findall(r'%n|%1|\[name\]|\[mb\]', text))
                        self.assertEqual(places.setdefault(name, marks), marks, name)
                        self.assertEqual(re.findall(r'%(?![n1])', text), [], name)
                        self.assertTrue(text.strip() and not re.search(r'[—!]', text), f'{name}: {text}')

    def test_the_language_of_windows_and_the_direction(self):
        numbers = {code: found['LangOptions']['LanguageID'] for code, found in self.files.items()}
        self.assertEqual(len(set(numbers.values())), len(numbers))
        self.assertEqual({key: numbers[key] for key in ('zh', 'fa', 'kk')}, {'zh': '$0804', 'fa': '$0429', 'kk': '$043F'})
        self.assertEqual({code for code, found in self.files.items() if found['LangOptions'].get('RightToLeft') == 'yes'}, {'fa', 'ur'})


class List(unittest.TestCase):
    def test_our_sentences_come_from_the_dictionaries(self):
        words = languages.sentences(CATALOGS)
        self.assertEqual(set(words), set(CATALOGS))
        for code in ('en', 'ru'):
            for name, key in languages.WORDS.items():
                self.assertEqual(words[code][name], CATALOGS[code][key].replace('{folder}', '%1'))
        self.assertNotEqual(words['ru']['DeleteData'], words['en']['DeleteData'])
        # A sentence that is missing, or that would break the list, is shown in English.
        broken = {'setup.path': 'zwei\nZeilen', 'setup.notBack': 'ohne Ordner', 'setup.project': '100 % frei', 'setup.quitFirst': 'Beenden'}
        german = languages.sentences({**CATALOGS, 'de': broken})['de']
        english = words['en']
        self.assertEqual([german[name] == english[name] for name in ('AddPath', 'NotBack', 'OpenProject', 'WaitCommand', 'QuitFirst')],
                         [True, True, True, True, False])

    def test_the_file_for_the_compiler(self):
        with tempfile.TemporaryDirectory() as temp:
            inno = Path(temp) / 'Inno Setup 6'
            (inno / 'Languages').mkdir(parents=True)
            for _, _, official in languages.LANGUAGES[1:]:
                if official and official != 'Korean.isl':
                    (inno / 'Languages' / official).write_text('')
            said = io.StringIO()
            with redirect_stderr(said), patch.dict(languages.os.environ, {'GITHUB_ACTIONS': ''}):
                path = languages.write(temp, inno)
            with patch.dict(languages.os.environ, {'GITHUB_ACTIONS': 'true'}), self.assertRaisesRegex(ValueError, 'Korean.isl'):
                languages.write(temp, inno)
            text = path.read_text(encoding='utf-8-sig')
        self.assertTrue(text.startswith('; Written by'))
        rows = dict(re.findall(r'^Name: "(\w+)"; MessagesFile: "([^"]+)"$', text, re.M))
        self.assertEqual(set(rows), {name for name, _, _ in languages.LANGUAGES} - {'ko'})
        self.assertIn('ko', said.getvalue())            # An older compiler without it: the build says so and goes on.
        self.assertEqual(rows['pt_br'], 'compiler:Languages\\BrazilianPortuguese.isl')
        self.assertEqual(rows['fa'], f'compiler:Default.isl,{languages.OWN / "fa.isl"}')
        messages = re.findall(r'^(\w+)\.(\w+)=(.+)$', text, re.M)
        self.assertEqual(len(messages), len(rows) * len(languages.WORDS))

    def test_a_check_of_the_files_has_the_same_english(self):
        plain = (ROOT / 'packaging/windows-english.iss').read_text(encoding='utf-8')
        with patch.object(languages, 'LANGUAGES', languages.LANGUAGES[:1]):
            made = languages.script(None, languages.sentences(CATALOGS))
        self.assertEqual(plain.split('\n', 1)[1], made.split('\n', 1)[1])


class RealSetup(unittest.TestCase):
    def test_the_check_reads_files_of_old_and_new_versions(self):
        text = '[LangOptions]\r\nLanguageCodePage=1251\r\n[Messages]\r\nButtonNext=&Далее >\r\n'
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, 'Russian.isl')
            for raw in (text.encode('cp1251'), text.encode(), text.encode('utf-8-sig')):
                path.write_bytes(raw)
                self.assertEqual(verify_setup_languages.official(path)['ButtonNext'], '&Далее >')
        self.assertEqual(verify_setup_languages.official(languages.OWN / 'fa.isl')['ButtonNext'], '&بعدی')


class Script(unittest.TestCase):
    def test_nobody_is_asked_and_nothing_stays_english(self):
        self.assertIn('\nShowLanguageDialog=no\n', ISS)
        self.assertIn('\nUsePreviousLanguage=no\n', ISS)
        used = set(re.findall(r"CustomMessage\('(\w+)'\)", ISS)) | set(re.findall(r'\{cm:(\w+)', ISS))
        standard = {'AdditionalIcons', 'CreateDesktopIcon', 'LaunchProgram'}       # Every file of Inno Setup has them.
        self.assertEqual(used, set(languages.WORDS) | standard)
        self.assertEqual(re.findall(r"MsgBox\('", ISS), [])
        self.assertEqual(re.findall(r"Result := '[^']", ISS), [])
        self.assertEqual(re.findall(r'(?:Description|GroupDescription): "(?!\{cm:)', ISS), [])

    def test_the_line_at_the_next_sign_in_goes_with_the_program(self):
        body = ISS[ISS.index('procedure ForgetReturn'):ISS.index('procedure CurUninstallStepChanged')]
        self.assertEqual(body.count(f"'{return_proxy.KEY}'"), 2)
        self.assertEqual(body.count(f"'{return_proxy.NAME}'"), 2)
        self.assertIn("ExpandConstant('{app}\\')", body)                            # Never the line of another copy.
        self.assertLess(ISS.index('  PutBack;\n'), ISS.index('  ForgetReturn;\n'))

    def test_a_release_has_the_files_and_hands_the_list_over(self):
        needed = {'packaging/windows_languages.py', 'packaging/locale_coverage.py', 'packaging/windows-english.iss',
                  *(f'packaging/windows-languages/{path.name}' for path in languages.OWN.glob('*.isl'))}
        self.assertLessEqual(needed, build_asset_wheel.DESKTOP_FILES)
        with tempfile.TemporaryDirectory() as temp:
            dist, calls = Path(temp).resolve(), []

            def run(argv):
                calls.append([str(part) for part in argv])
                option = next(part for part in calls[-1] if part.startswith('/DLanguagesFile='))
                calls.append(Path(option.partition('=')[2]).read_text(encoding='utf-8-sig'))
                (dist / 'proxy-workbench-9.8.7-windows-arm64-setup.exe').write_bytes(b'')

            with patch.object(build_windows, 'run', run), redirect_stderr(io.StringIO()), \
                    patch.dict(languages.os.environ, {'GITHUB_ACTIONS': ''}):
                setup, _ = build_windows.build_installer(ROOT, dist, '9.8.7', compiler=str(dist / 'iscc.exe'), arm64=True)
            self.assertEqual(setup.name, 'proxy-workbench-9.8.7-windows-arm64-setup.exe')
            self.assertIn('Name: "fa"', calls[1])
            self.assertEqual([path.name for path in dist.iterdir()], [setup.name])      # The list is not left beside the programs.


if __name__ == '__main__':
    unittest.main()
