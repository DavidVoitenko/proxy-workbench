"""The archives of the browser extension on the website are built from extensions/browser and nothing else."""
import importlib.util
import os
from pathlib import Path
import re
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
ARCHIVES = ROOT / 'docs' / 'assets' / 'extension'
ADDRESS = 'https://proxyworkbench.com/assets/extension/'
AGAIN = ('python3 packaging/build_extension.py --out dist/extension, then copy each '
         'dist/extension/proxy-workbench-extension-<browser>-<version>.zip to '
         'docs/assets/extension/proxy-workbench-extension-<browser>.zip')


def builder():
    spec = importlib.util.spec_from_file_location('build_extension', ROOT / 'packaging' / 'build_extension.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def lines(data):
    return data.replace(b'\r\n', b'\n')


class ExtensionArchives(unittest.TestCase):
    def test_archives_hold_exactly_the_present_sources(self):
        build = builder()
        for target in build.TARGETS:
            with self.subTest(target), zipfile.ZipFile(ARCHIVES / f'proxy-workbench-extension-{target}.zip') as archive:
                # Git on Windows changes the ends of lines, so only the other systems compare the bytes of the archives.
                found = {name: lines(archive.read(name)) for name in archive.namelist()}
                wanted = {name: lines(data) for name, data in build.collect_target_payloads(target)}
                self.assertEqual(sorted(found), sorted(wanted), 'Build them again: ' + AGAIN)
                self.assertEqual([name for name in wanted if found[name] != wanted[name]], [], 'Build them again: ' + AGAIN)
                if os.name == 'posix':
                    self.assertTrue(Path(archive.filename).read_bytes() == build.build_zip_bytes(build.collect_target_payloads(target)),
                                    'Build them again: ' + AGAIN)

    def test_every_guide_leads_to_both_archives(self):
        guides = sorted((ROOT / 'docs' / 'start').glob('extension*.md'))
        self.assertEqual(len(guides), 24)      # One guide in each language of the site
        for guide in guides:
            with self.subTest(guide.name):
                named = re.findall(re.escape(ADDRESS) + r'([\w.-]+)\)', guide.read_text(encoding='utf-8'))
                self.assertEqual(named, ['proxy-workbench-extension-chrome.zip', 'proxy-workbench-extension-firefox.zip'])
                for name in named:
                    self.assertTrue((ARCHIVES / name).is_file(), name)


if __name__ == '__main__':
    unittest.main()
