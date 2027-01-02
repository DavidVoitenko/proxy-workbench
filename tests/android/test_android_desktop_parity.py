# SPDX-License-Identifier: GPL-3.0-only
"""The phone repeats the words, files and conclusions of the desktop.

The Go and Java tests of native/android-vpn compare the phone with recorded examples. These tests
compare the examples with the present desktop modules. After an intended change of a module run
native/android-vpn/tests/desktop/golden.py and bring the phone in line.
"""
import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from proxy_workbench.unblock.servers import entry_wizard
from proxy_workbench.unblock.diagnosis import field_report
from proxy_workbench.unblock.sharing import handoff

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
SPEC = importlib.util.spec_from_file_location('android_golden', PHONE / 'tests/desktop/golden.py')
golden = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(golden)
HINT = 'The desktop answers differently now. Run native/android-vpn/tests/desktop/golden.py and update the phone.'


def plain(value):
    return json.loads(json.dumps(value))


class RecordedExamples(unittest.TestCase):
    def test_diagnosis(self):
        cases = json.loads((golden.ENGINE / 'diagnose.json').read_text(encoding='utf-8'))
        self.assertGreater(len(cases), 100)
        for number, case in enumerate(cases):
            with self.subTest(number=number, code=case['report'].get('code')):
                network = golden.Replay(case['calls'], case['six'])
                try:
                    found = plain(golden.measured(case, network))
                except (KeyError, IndexError):          # it asked for something that was not recorded
                    self.fail(HINT)
                self.assertEqual(found, {name: case[name] for name in found}, HINT)
                self.assertEqual({key: count for (_, key), count in network.used.items()},
                                 {key: len(rows) for calls in case['calls'].values() for key, rows in calls.items()}, HINT)

    @unittest.skipUnless((ROOT / 'proxy_workbench/unblock/nodes/proxy_lines.py').is_file(), 'the reader of the desktop is not in this branch yet')
    def test_spellings_of_proxies(self):
        spec = importlib.util.spec_from_file_location('android_proxies', PHONE / 'tests/desktop/proxies.py')
        proxies = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(proxies)
        saved = json.loads(proxies.FILE.read_text(encoding='utf-8'))
        self.assertGreater(len(saved), 200)
        for row, fresh in zip(saved, plain(proxies.answers()), strict=True):
            with self.subTest(text=row['text']):
                self.assertEqual(row, fresh, HINT.replace('golden.py', 'proxies.py'))

    def test_openvpn_files(self):
        spec = importlib.util.spec_from_file_location('android_ovpn', PHONE / 'tests/desktop/ovpn.py')
        ovpn = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ovpn)
        saved = json.loads(ovpn.FILE.read_text(encoding='utf-8'))
        self.assertGreater(len(saved), 40)
        for row, fresh in zip(saved, plain(ovpn.answers()), strict=True):
            with self.subTest(text=row['text'][-60:]):
                self.assertEqual(row, fresh, HINT.replace('golden.py', 'ovpn.py'))

    def test_ai_services(self):
        spec = importlib.util.spec_from_file_location('android_services', PHONE / 'tests/desktop/services.py')
        services = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(services)
        self.assertEqual(json.loads(services.FILE.read_text(encoding='utf-8')), plain(services.table()), HINT.replace('golden.py', 'services.py'))

    def test_everything_else(self):
        saved, fresh = json.loads(golden.PHONE.read_text(encoding='utf-8')), plain(golden.phone())
        for name in ('qr', 'reports', 'ways', 'public', 'approved', 'pinned', 'weeks', 'words', 'mirrors', 'tasks'):
            with self.subTest(name=name):
                self.assertEqual(saved[name], fresh[name], HINT)
        self.assertEqual(json.loads((golden.ENGINE / 'tasks.json').read_text(encoding='utf-8')), plain(golden.tasks()), HINT)
        # Seals and nonces are random, so the saved files are opened instead.
        for case in saved['bundles']:
            with self.subTest(bundle=case['name']):
                found = golden.opened(base64.b64decode(case['data']), case['password'] or None, case['now'])
                self.assertEqual(found, {key: case[key] for key in found}, HINT)
        for case in saved['series']:
            self.assertEqual(handoff.join_chunks(case['codes']), base64.b64decode(case['data']))

    def test_answers_of_the_phone(self):
        for case in json.loads(golden.PHONE.read_text(encoding='utf-8'))['tasks']:
            answer = entry_wizard._unpack('result', case['result'])
            self.assertEqual({key: answer[key] for key in ('sites', 'control', 'target')}, case['answer'])
            self.assertFalse(answer['vpn'])


class SharedConstants(unittest.TestCase):
    """The lists in the Go code. The Java ones are compared by PhoneTest with `words` of phone.json."""

    def source(self, name):
        return (PHONE / 'engine' / name).read_text(encoding='utf-8')

    def test_entry_sites(self):
        look = self.source('look.go')
        self.assertEqual(tuple(re.search(r'entrySites\s*= strings\.Fields\("([^"]+)"\)', look)[1].split()), entry_wizard.SITES)
        block = look[look.index('entryControl = '):look.index('func (t *entryTask) valid')]
        self.assertEqual(tuple(re.findall(r'\{"([^"]+)", "([^"]+)"\}', block)), entry_wizard.CONTROL)

    def test_sites_that_prove_a_server(self):
        from proxy_workbench.unblock.diagnosis import blocked_sites
        engine = (golden.ENGINE.parent / 'services.go').read_text(encoding='utf-8')
        listed = re.findall(r'"([^"]+)"', re.search(r'var proofSites = \[\]string\{([^}]*)\}', engine)[1])
        self.assertEqual(listed, [site for site in blocked_sites.SITES if site != 'www.gstatic.com'])

    def test_block_pages(self):
        net, probes = golden.net, self.source('probes.go')
        def words(name):
            return tuple(re.search(name + r'\s*= strings\.Fields\(`([^`]+)`\)', probes)[1].split())
        self.assertEqual(words('blockHosts'), net._BLOCK_HOSTS)
        self.assertEqual(words('blockPaths'), net._BLOCK_PATHS)
        block = probes[probes.index('blockTexts = []string{'):probes.index('captchaTexts = ')]
        found = [a or b for a, b in re.findall(r'"((?:[^"\\]|\\.)*)"|`([^`]*)`', block)]
        self.assertEqual(tuple(found), net._BLOCK_TEXT)
        self.assertEqual(int(re.search(r'enough\s*= (\d+) << 10', probes)[1]) << 10, net.SAMPLE)

    def test_forms_of_the_bypass_have_honest_names(self):
        source = (PHONE / 'src/check/FieldReport.java').read_text(encoding='utf-8')
        names = re.findall(r'"(desync:[a-z-]+)"', re.search(r'FORMS = \{([^}]+)\}', source)[1])
        self.assertEqual(len(names), 3)
        self.assertLessEqual(set(names), set(field_report.METHODS))
        self.assertEqual(self.source('hello.go').count('{cut: '), 3)


@unittest.skipUnless(os.environ.get('JAVA_HOME') and shutil.which('javac', path=str(Path(os.environ.get('JAVA_HOME', '.'), 'bin'))),
                     'JAVA_HOME with a JDK is needed')
class FilesOfThePhone(unittest.TestCase):
    def test_protected_keys_open_on_the_desktop(self):
        tools = Path(os.environ['JAVA_HOME'], 'bin')
        # The same rule as in build.sh: whatever needs no Android runs here.
        names = [path.relative_to(PHONE).as_posix() for path in sorted((PHONE / 'src').rglob('*.java'), key=lambda path: path.name)
                 if not re.search(r'^import android|android\.os\.|Context context|extends Screen', path.read_text('utf-8'), re.M)]
        with tempfile.TemporaryDirectory() as work:
            sealed = Path(work, 'keys.pwb')
            for command in ([tools / 'javac', '-nowarn', '-encoding', 'UTF-8', '-d', work, *names, 'tests/unit/state/Texts.java', 'tests/unit/state/PhoneTest.java'],
                            [tools / 'java', '-cp', work, 'org.proxyworkbench.vpn.state.PhoneTest']):
                done = subprocess.run(command, cwd=PHONE, timeout=300, capture_output=True, env=dict(os.environ, PWB_SEALED=str(sealed)))
                self.assertEqual(done.returncode, 0, done.stderr.decode(errors='replace')[-4000:])
            password = Path(work, 'keys.pwb.password').read_text('ascii')
            found = handoff.unpack_nodes(sealed.read_bytes(), password)
        self.assertEqual([(node.name, node.server) for node in found.nodes], [('a', 'a.example')])


if __name__ == '__main__':
    unittest.main()
