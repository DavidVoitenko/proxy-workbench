"""Names in the repository must exist on Windows, and no scratch file may be committed."""
from pathlib import Path
import re
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'{name}{number}' for name in ('COM', 'LPT') for number in range(1, 10))}


def unusable(path):
    """Characters, endings and device names that Windows refuses."""
    return (re.search(r'[<>:"|?*\\\x00-\x1f]', path) is not None
            or any(part.endswith((' ', '.')) or part.split('.')[0].upper() in RESERVED for part in path.split('/')))


class RepositoryNames(unittest.TestCase):
    def setUp(self):
        if not (ROOT / '.git').exists():
            self.skipTest('needs a Git checkout')
        listed = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=True).stdout
        self.files = [name for name in listed.decode('utf-8').split('\0') if name]

    def test_every_name_can_be_checked_out_on_windows(self):
        self.assertTrue(unusable('" $0}') and unusable('docs/aux.md') and not unusable('docs/index.zh-CN.html'))
        self.assertEqual([name for name in self.files if unusable(name)], [])
        folded = {}
        for name in self.files:
            folded.setdefault(name.casefold(), []).append(name)
        self.assertEqual([names for names in folded.values() if len(names) > 1], [])

    def test_no_loose_data_in_the_root(self):
        loose = [name for name in self.files if '/' not in name and name.endswith(('.json', '.log', '.tmp', '.orig', '.rej'))]
        self.assertEqual(sorted(loose), ['glama.json', 'service.example.json'])


if __name__ == '__main__':
    unittest.main()
