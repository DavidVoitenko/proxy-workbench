"""Offline checks for the instructions a visitor of the READMEs sees before a release link.

The download page of the website has the same checks in test_site.py.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from proxy_workbench.base.branding import PRODUCT_VERSION
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]
WINDOWS = "(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash"
MAC = "shasum -a 256 'FILE'"
GUIDANCE = {
    'en': ('no publisher signature', 'Do not open the file', 'missing or differs',
           'does not verify the publisher'),
    'ru': ('без подписи издателя', 'Не открывайте файл', 'суммы нет, она отличается',
           'не подтверждает издателя'),
}


class DownloadGuidance(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_windows_checks_just_the_file_copied_from_explorer(self):
        command = 'certutil.exe -hashfile "FILE" SHA256'
        for suffix in ('.md', '.ru.md'):
            guide = (ROOT / 'docs/program' / ('download-warnings' + suffix)).read_text(encoding='utf-8')
            self.assertIn(command, guide)
            self.assertIn(WINDOWS, guide)
            self.assertNotIn(r'Get-FileHash ~\Downloads\*', guide)
        if os.name == 'nt':
            home = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'Мои загрузки'
            home.mkdir()
            sample = home / 'local [1].zip'
            sample.write_bytes(b'local sample only')
            (home / 'local 1.zip').write_bytes(b'another file')
            shell = Path(os.environ['SystemRoot']) / 'System32/cmd.exe'
            # PowerShell 7 is present on the runners but optional on a local Windows installation.
            powershell = shutil.which('pwsh.exe') or shell.parent / 'WindowsPowerShell/v1.0/powershell.exe'
            # Only fixed fixture names enter commands. The directory can contain arbitrary characters.
            for args in ([shell, '/D', '/V:OFF', '/C', 'certutil.exe', '-hashfile', sample.name, 'SHA256'],
                         [powershell, '-NoProfile', '-NonInteractive', '-Command', WINDOWS.replace('FILE', sample.name)]):
                with self.subTest(shell=args[0]):
                    result = subprocess.run(args, cwd=home, stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
                    self.assertEqual(result.returncode, 0, (result.stderr[:1200], result.stdout[:400]))
                    hashes = re.findall(rb'[0-9a-f]{64}', result.stdout.lower())
                    self.assertEqual(hashes, [hashlib.sha256(sample.read_bytes()).hexdigest().encode()])

    def test_every_language_says_what_to_do_on_an_older_mac(self):
        guides = sorted((ROOT / 'docs/start').glob('free-vpn-mac*.md'))
        self.assertEqual(len(guides), 24)
        for guide in guides:
            lang = guide.name.removeprefix('free-vpn-mac.').removesuffix('.md').replace('md', 'en')
            page = (ROOT / f'docs/_data/site/{lang}.yml').read_text(encoding='utf-8')
            for text in (guide.read_text(encoding='utf-8'), page):
                with self.subTest(lang=lang):
                    self.assertTrue([line for line in text.splitlines()
                                     if 'macOS 14' in line and re.search('Control|Ctrl|Contrôle', line)])
        for name in ('download-warnings.md', 'download-warnings.ru.md'):
            text = (ROOT / 'docs/program' / name).read_text(encoding='utf-8')
            self.assertRegex(text, r'\| 15 .*\*\*(?:Open Anyway|Всё равно открыть)\*\*')
            self.assertRegex(text, r'\| .*11 .*14 \| .*Control')

    def check_guidance(self, text, languages):
        # Include linked release badges, even when they precede the download button.
        # Only the list of checksums may come earlier: the guidance names it as the source to compare with.
        sums = f'/proxy-workbench/releases/download/v{PRODUCT_VERSION}/SHA256SUMS)'
        before, *after = re.split(rf'(?!{re.escape(sums)})/proxy-workbench/releases', text, maxsplit=1)
        self.assertTrue(after)
        for marker in (sums, PRODUCT_VERSION, 'SHA-256', '64', WINDOWS, MAC, 'download-warnings.md'):
            self.assertIn(marker, before)
        for lang in languages:
            for marker in GUIDANCE[lang]:
                self.assertIn(marker, before)

    def test_readmes_include_the_commands_before_the_first_release_badge(self):
        for lang, name in [('en', 'README.md'), ('ru', 'docs/readme/README.ru.md')]:
            with self.subTest(lang=lang):
                text = (ROOT / name).read_text(encoding='utf-8')
                # The buttons on the first screen lead straight to the files. The line under them leads to the check.
                buttons, line, rest = text.partition('](#check-the-file)')
                self.assertTrue(line)
                # Counted as the reader sees it: a button is a picture for each theme and width, which takes much markup,
                # and the addresses behind the links to the site, the bot and the channel are not seen either.
                between = re.sub(r'<[^>]*>|\]\([^)]*\)', '', '<a href="' + buttons[buttons.rindex('/proxy-workbench/releases'):])
                self.assertLess(len(between), 300)
                self.assertNotIn('\n## ', buttons)
                self.check_guidance(rest, [lang])
        for name, heading in (('download-warnings.md', '# If your system warns about a download'),
                              ('download-warnings.ru.md', '# Если система предупредила о загрузке')):
            guide = (ROOT / 'docs/program' / name).read_text(encoding='utf-8')
            for command in (WINDOWS, MAC):
                self.assertEqual(guide.count(command), 1, name)
            self.assertIn(heading, guide)

    def test_examples_hash_an_inert_file_with_spaces_where_commands_are_available(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        sample = home / 'local sample.txt'
        sample.write_bytes(b'local sample only')
        expected = hashlib.sha256(sample.read_bytes()).hexdigest()
        # Run fixed commands only, never interpolate page content into a shell.
        commands = [['shasum', '-a', '256', sample.name],
                    ['pwsh', '-NoProfile', '-NonInteractive', '-Command', WINDOWS.replace('FILE', sample.name)]]
        for args in commands:
            with self.subTest(command=args[0]):
                executable = shutil.which(args[0])
                if not executable or (os.name == 'nt' and not executable.lower().endswith('.exe')):
                    self.skipTest(f'{args[0]} unavailable')
                result = subprocess.run([executable, *args[1:]], cwd=home, capture_output=True, text=True, timeout=15, check=True)
                self.assertEqual(result.stdout.strip().split()[0].lower(), expected)
