"""Unit tests for the local F-Droid recipe, source build script and lint workflow."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
# Windows may put the WSL launcher ahead of Git Bash.
BASH = Path(os.environ['ProgramFiles']) / 'Git/bin/bash.exe' if os.name == 'nt' else 'bash'
sys.path.insert(0, str(ROOT / 'packaging/fdroid'))

import check_recipe


class FdroidRecipeTests(unittest.TestCase):
    def test_real_metadata_and_build_script_pass(self):
        data = check_recipe.check_metadata()
        self.assertEqual(data['License'], 'GPL-3.0-only')
        self.assertEqual(data['Builds'][-1]['versionName'], data['CurrentVersion'])
        script = check_recipe.check_build_script()
        self.assertIn('WITHOUT_TOR', script)

    def test_rejects_bad_metadata_cases(self):
        base = check_recipe.METADATA_PATH.read_text(encoding='utf-8')
        cases = (
            ('versionCode mismatch', base.replace('versionCode: 4006001', 'versionCode: 123'), 'versionCode'),
            ('summary too long', base.replace(
                'One-button free VPN and proxy client without an account',
                'A' * 85), 'Summary'),
            ('crlf endings', base.replace('\n', '\r\n'), 'LF line endings'),
            ('wrong license', base.replace('License: GPL-3.0-only', 'License: Proprietary'), 'GPL-3.0-only'),
            ('unknown category', base.replace('  - Connectivity', '  - NotACategory'), 'Unknown F-Droid categories'),
            ('missing WITHOUT_TOR=1', base.replace('WITHOUT_TOR=1 ', ''), 'WITHOUT_TOR=1'),
            ('forbidden term in build', base.replace('bash packaging/fdroid/build.sh v4.6.1',
                                                   'curl -s x && bash packaging/fdroid/build.sh v4.6.1'), 'curl'),
            ('current version mismatch', base.replace('CurrentVersion: 4.6.1', 'CurrentVersion: 4.3.0'), 'CurrentVersion'),
            ('path traversal output', base.replace('build/fdroid/workbench-vpn-arm64-unsigned.apk',
                                                   '../escape.apk'), 'Unsafe build output path'),
        )
        for label, text, pattern in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as temp:
                meta = Path(temp) / 'org.proxyworkbench.vpn.yml'
                meta.write_bytes(text.encode('utf-8'))
                with self.assertRaisesRegex(ValueError, pattern):
                    check_recipe.check_metadata(meta)

    def test_rejects_bad_build_script_cases(self):
        base = check_recipe.BUILD_SCRIPT.read_text(encoding='utf-8')
        for label, mutated, pattern in (
            ('missing guard', base.replace('WITHOUT_TOR', 'OTHER_FLAG'), 'WITHOUT_TOR'),
            ('curl added', base + '\ncurl https://example.invalid\n', 'curl'),
            ('libtor added', base + '\n# libtor.so\n', 'libtor.so'),
            ('gms added', base + '\n# com.google.android.gms\n', 'com.google.android.gms'),
        ):
            with self.subTest(case=label), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / 'build.sh'
                path.write_text(mutated, encoding='utf-8', newline='\n')
                with self.assertRaisesRegex(ValueError, pattern):
                    check_recipe.check_build_script(path)

    def test_run_fdroid_lint_uses_temp_workspace_and_cleans_up(self):
        seen = {}

        def ok_runner(cmd, **kwargs):
            seen['cmd'] = cmd
            seen['cwd'] = Path(kwargs['cwd'])
            self.assertTrue((seen['cwd'] / 'config.yml').is_file())
            self.assertTrue((seen['cwd'] / 'metadata' / 'org.proxyworkbench.vpn.yml').is_file())
            return mock.Mock(returncode=0, stdout='lint ok', stderr='')

        output = check_recipe.run_fdroid_lint(runner=ok_runner, fdroid_bin='/usr/bin/fdroid')
        self.assertEqual(output, 'lint ok')
        self.assertEqual(seen['cmd'], ['/usr/bin/fdroid', 'lint', 'org.proxyworkbench.vpn'])
        self.assertFalse(seen['cwd'].exists())

        def fail_runner(cmd, **kwargs):
            return mock.Mock(returncode=1, stdout='', stderr='bad field')

        with self.assertRaisesRegex(ValueError, 'fdroid lint failed'):
            check_recipe.run_fdroid_lint(runner=fail_runner, fdroid_bin='/usr/bin/fdroid')

        with mock.patch.object(check_recipe.shutil, 'which', return_value=None):
            with self.assertRaisesRegex(ValueError, 'fdroid CLI is unavailable'):
                check_recipe.run_fdroid_lint()

    def test_build_script_syntax_and_workflow(self):
        result = subprocess.run([BASH, '-n'], input=check_recipe.BUILD_SCRIPT.read_bytes(),
                                capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        wf = (ROOT / '.github/workflows/fdroid-lint.yml').read_text(encoding='utf-8')
        self.assertIn('contents: read', wf)
        self.assertIn('python3 packaging/fdroid/check_recipe.py --run-lint', wf)
        self.assertNotIn('git push', wf)


if __name__ == '__main__':
    unittest.main()
