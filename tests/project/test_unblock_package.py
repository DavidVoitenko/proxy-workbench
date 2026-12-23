"""Every data file next to the code must reach the wheel and the frozen builds."""
from pathlib import Path
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / 'proxy_workbench'
SETUPTOOLS = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['tool']['setuptools']


class PackageData(unittest.TestCase):
    def test_json_files_are_declared(self):
        declared = {PACKAGE / name for name in SETUPTOOLS['package-data']['proxy_workbench']}
        declared |= {PACKAGE / 'unblock' / name for name in SETUPTOOLS['package-data']['proxy_workbench.unblock']}
        present = {path for folder in ('data', 'unblock') for path in (PACKAGE / folder).glob('*.json')}
        self.assertTrue(present)
        self.assertEqual(present - declared, set())
        self.assertEqual({path for path in declared if not path.is_file()}, set())


if __name__ == '__main__':
    unittest.main()
