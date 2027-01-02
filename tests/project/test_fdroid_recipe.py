"""Unit tests for the F-Droid recipe, its source build script, the package without its own updates and the lint workflow."""
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[2]
ANDROID = ROOT / 'native/android-vpn'
# Windows may put the WSL launcher ahead of Git Bash.
BASH = Path(os.environ['ProgramFiles']) / 'Git/bin/bash.exe' if os.name == 'nt' else 'bash'
sys.path.insert(0, str(ROOT / 'packaging/fdroid'))

import check_recipe

RELEASE = runpy.run_path(str(ANDROID / 'release/release.py'))


class FdroidRecipeTests(unittest.TestCase):
    def test_real_metadata_and_build_script_pass(self):
        data = check_recipe.check_metadata()
        self.assertEqual(data['License'], 'GPL-3.0-only')
        self.assertEqual(data['Builds'][-1]['versionName'], data['CurrentVersion'])
        self.assertEqual(set(data['AntiFeatures']), {'NonFreeAssets', 'NonFreeNet'})
        self.assertIn('WARP', data['AntiFeatures']['NonFreeNet']['en-US'])
        script = check_recipe.check_build_script()
        self.assertIn('WITHOUT_TOR', script)

    def test_its_files_have_lf_endings_on_every_computer(self):
        if not (ROOT / '.git').exists():
            self.skipTest('Not a git checkout')
        files = [str(path.relative_to(ROOT)) for path in (
            check_recipe.METADATA_PATH, check_recipe.BUILD_SCRIPT, ANDROID / 'build.sh', ANDROID / 'engine/go.mod')]
        done = subprocess.run(['git', 'check-attr', 'eol', '--', *files], cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertEqual([line.rsplit(': ', 1)[1] for line in done.stdout.splitlines()], ['lf'] * len(files), done.stdout)

    def test_rejects_bad_metadata_cases(self):
        base = check_recipe.METADATA_PATH.read_text(encoding='utf-8')
        version = check_recipe.branding.PRODUCT_VERSION
        code = RELEASE['version']('v' + version)[1]
        cases = (
            ('versionCode mismatch', base.replace(f'    versionCode: {code}', '    versionCode: 123'), 'versionCode'),
            ('texts belong to fastlane', base.replace('AutoName: Workbench VPN', 'AutoName: Workbench VPN\nSummary: One button'), 'fastlane'),
            ('crlf endings', base.replace('\n', '\r\n'), 'LF line endings'),
            ('wrong license', base.replace('License: GPL-3.0-only', 'License: Proprietary'), 'GPL-3.0-only'),
            ('unknown category', base.replace('  - VPN & Proxy', '  - Internet'), 'Unknown F-Droid categories'),
            ('marking without a reason', re.sub(r'(?m)^  NonFreeNet:\n    en-US: .*\n .*\n', '  NonFreeNet: yes\n', base), 'needs a reason'),
            ('unknown marking', base.replace('NonFreeNet:', 'FreeNet:'), 'Unknown F-Droid marking'),
            ('private mail', base.replace('contact@proxyworkbench.com', 'someone@example.com'), 'public address'),
            ('missing WITHOUT_TOR=1', base.replace('WITHOUT_TOR=1 ', ''), 'WITHOUT_TOR=1'),
            ('forbidden term in build', base.replace('- ./make.bash', '- curl -s x | bash'), 'curl'),
            ('version written into the build', base.replace('v$$VERSION$$', 'v' + version), 'next release'),
            ('another Go', re.sub(r'go@go[\d.]+', 'go@go1.2.3', base), 'must compile Go'),
            ('another build-tools', re.sub(r'build-tools;[\d.]+', 'build-tools;30.0.0', base), 'build-tools'),
            ('no fastlane below subdir', base.replace('subdir: packaging/stores/fdroid', 'subdir: packaging'), 'fastlane'),
            ('current version mismatch', base.replace(f'CurrentVersion: {version}', 'CurrentVersion: 4.3.0'), 'CurrentVersion'),
            ('versions are not found', base.replace(r'CurrentVersionCode:\s*(\d+)', r'NoSuchCode:\s*(\d+)'), 'does not find'),
            ('path traversal output', base.replace('out/workbench-vpn-arm64-unsigned.apk', '../escape.apk'), 'Unsafe build output path'),
        )
        for label, text, pattern in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as temp:
                self.assertNotEqual(text, base)
                meta = Path(temp) / 'org.proxyworkbench.vpn.yml'
                meta.write_bytes(text.encode('utf-8'))
                with self.assertRaisesRegex(ValueError, pattern):
                    check_recipe.check_metadata(meta)

    def test_reads_what_the_formatter_of_fdroid_writes(self):
        data, order = check_recipe.parse_metadata(
            'Marks:\n  One:\n    en-US: a long\n      sentence\nList:\n  - a & b\n  - c | d\n    > e\n\nBuilds:\n  - versionName: 1.0.0\n'
            '    versionCode: 5\n    rm:\n      - x\n      - y\n  - versionName: 1.0.1\nCheck: \n  a|b\n')
        self.assertEqual(data, {'Marks': {'One': {'en-US': 'a long sentence'}}, 'List': ['a & b', 'c | d > e'], 'Check': 'a|b',
                                'Builds': [{'versionName': '1.0.0', 'versionCode': 5, 'rm': ['x', 'y']}, {'versionName': '1.0.1'}]})
        self.assertEqual(order, ['Marks', 'List', 'Builds', 'Check'])
        for broken in ('A: 1\nA: 2\n', 'A:\n', '\tA: 1\n', '  A: 1\n', 'no key\n'):
            with self.subTest(broken), self.assertRaises(ValueError):
                check_recipe.parse_metadata(broken)

    def test_recipe_for_a_request_names_the_full_commit(self):
        commit = '0123456789abcdef' * 2 + '01234567'
        text = check_recipe.submission(commit)
        self.assertEqual(check_recipe.parse_metadata(text)[0]['Builds'][-1]['commit'], commit)
        with self.assertRaisesRegex(ValueError, 'full commit'):
            check_recipe.submission('v4.7.0')

    def test_source_tree_has_nothing_that_the_scanner_refuses(self):
        found = check_recipe.tree_findings(
            ['a/LICENSE', 'a/list.gz', 'docs/x.zip', 'lib/libtor.so.1', 'web/package.json', 'app/package.json', 'app/yarn.lock',
             'rust/Cargo.lock', 'rust/peer/Cargo.toml', 'docsx/y.jar'], ['docs'])
        self.assertEqual([row.partition(':')[0] for row in found], ['a/list.gz', 'lib/libtor.so.1', 'web/package.json', 'docsx/y.jar'])
        data = check_recipe.check_metadata()
        if not (ROOT / '.git').exists():
            self.skipTest('Not a git checkout')
        names = check_recipe.check_tree(data)
        self.assertTrue(check_recipe.tree_findings(names, []), 'Without rm the scanner has something to say, else rm is not needed')
        data['Builds'][-1]['rm'].append('no/such/folder')
        with self.assertRaisesRegex(ValueError, 'no/such/folder'):
            check_recipe.check_tree(data)

    def test_rejects_bad_build_script_cases(self):
        base = check_recipe.BUILD_SCRIPT.read_text(encoding='utf-8')
        for label, mutated, pattern in (
            ('missing guard', base.replace('WITHOUT_TOR', 'OTHER_FLAG'), 'WITHOUT_TOR'),
            ('the app updates itself', base.replace('release.py" store', 'release.py" manifest'), 'store'),
            ('tags of its own', base.replace("'s/^  tags=//p' ../build.sh", "''"), 'tags'),
            ('curl added', base + '\ncurl https://example.invalid\n', 'curl'),
            ('libtor added', base + '\n# libtor.so\n', 'libtor.so'),
            ('gms added', base + '\n# com.google.android.gms\n', 'com.google.android.gms'),
        ):
            with self.subTest(case=label), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / 'build.sh'
                path.write_text(mutated, encoding='utf-8', newline='\n')
                with self.assertRaisesRegex(ValueError, pattern):
                    check_recipe.check_build_script(path)

    def test_engine_is_built_with_the_tags_of_the_releases(self):
        self.assertIn('no_naive', check_recipe.engine_tags().split(','))
        script = re.search(r"tags=\$\((sed .+?)\)", check_recipe.BUILD_SCRIPT.read_text(encoding='utf-8'))[1]
        result = subprocess.run([BASH, '-c', script], cwd=ANDROID / 'engine', capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), check_recipe.engine_tags())

    def test_compiled_parts_of_go_libraries_are_found(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / 'ads.gz').write_bytes(b'\x1f\x8b\x08packed')
            (folder / 'words.json').write_text('{}', encoding='utf-8')
            (folder / 'core.bin').write_bytes(b'\x00asm\x01\x00\x00\x00')

            def go(*packages):
                text = '\n'.join(json.dumps({'Dir': temp, **package}, indent=1) for package in packages)
                return lambda command, **options: mock.Mock(returncode=0, stdout=text, stderr='')

            own = {'ImportPath': 'workbench.local/personal-vpn', 'EmbedFiles': ['ads.gz', 'words.json']}
            self.assertEqual([row[1:] for row in check_recipe.engine_parts(runner=go({'ImportPath': 'net'}, own))],
                             [('ads.gz', 9, 'gzip'), ('words.json', 2, 'data')])
            for bad, pattern in (({'ImportPath': 'example.org/x', 'EmbedFiles': ['core.bin']}, 'WebAssembly'),
                                 ({'ImportPath': 'example.org/x', 'EmbedFiles': ['ads.gz']}, 'gzip'),
                                 ({'ImportPath': 'example.org/x', 'SysoFiles': ['x.syso']}, 'object file')):
                with self.subTest(pattern), self.assertRaisesRegex(ValueError, pattern):
                    check_recipe.engine_parts(runner=go(own, bad))

    def test_run_fdroid_lint_uses_temp_workspace_and_cleans_up(self):
        seen = {}

        def ok_runner(cmd, **kwargs):
            seen['cmd'] = cmd
            seen['cwd'] = Path(kwargs['cwd'])
            self.assertTrue((seen['cwd'] / 'config.yml').is_file())
            self.assertIn('VPN & Proxy', (seen['cwd'] / 'config/categories.yml').read_text(encoding='utf-8'))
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
        for script in (check_recipe.BUILD_SCRIPT, check_recipe.FDROID_DIR / 'on_server.sh'):
            result = subprocess.run([BASH, '-n'], input=script.read_bytes(), capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
        wf = (ROOT / '.github/workflows/fdroid-lint.yml').read_text(encoding='utf-8')
        self.assertIn('contents: read', wf)
        self.assertIn('python3 packaging/fdroid/check_recipe.py --run-lint', wf)
        self.assertIn('bash packaging/fdroid/on_server.sh "$GITHUB_SHA"', wf)
        for word in ('git push', 'secrets.', 'upload-artifact', 'gh release'):
            self.assertNotIn(word, wf)

    @unittest.skipIf(os.name == 'nt', 'A POSIX shell')
    def test_server_script_never_runs_on_an_ordinary_computer(self):
        env = {key: value for key, value in os.environ.items() if key != 'GITHUB_ACTIONS'}
        result = subprocess.run([BASH, check_recipe.FDROID_DIR / 'on_server.sh', '0' * 40], env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn('Only for the image', result.stderr)


class PackageOfAStoreTests(unittest.TestCase):
    """F-Droid updates the app. Its package can neither look for a version nor install a file."""

    def test_manifest_and_source_of_a_store(self):
        with tempfile.TemporaryDirectory() as temp:
            build = Path(temp)
            RELEASE['for_store']('v4.7.0', build)
            store = (build / 'AndroidManifest.xml').read_text(encoding='utf-8')
            java = (build / 'Delivery.java').read_text(encoding='utf-8')
            RELEASE['manifest']('v4.7.0', build / 'ours.xml')
            ours = (build / 'ours.xml').read_text(encoding='utf-8')
        for word in RELEASE['SELF_UPDATE']:
            with self.subTest(word):
                self.assertIn(f'"{word}"', ours)
                self.assertNotIn(f'"{word}"', store)
        for word in ('android.permission.BIND_VPN_SERVICE', 'android.permission.INTERNET', '".TunnelService"', '".Restarted"', '"4007000"'):
            self.assertIn(word, store)
        self.assertIn('boolean STORE = true;', java)
        self.assertIn('boolean STORE = false;', (ANDROID / 'src/update/Delivery.java').read_text(encoding='utf-8'))

    def test_every_way_to_the_updates_is_closed_in_a_store(self):
        source = {path.relative_to(ANDROID / 'src').as_posix(): path.read_text(encoding='utf-8') for path in (ANDROID / 'src').rglob('*.java')}
        auto = source['update/AutoUpdate.java']
        self.assertIn('public static boolean on(Context context) { return !Delivery.STORE && ', auto)
        for method in ('void opened(Context window)', 'String known(Context context)', 'String ready(Context context)'):
            with self.subTest(method):
                body = auto.split(method + ' {\n', 1)[1]
                self.assertRegex(body, r'\A\s+if \(Delivery\.STORE\) return')
        # Each line that opens the page of the updates, with what keeps it shut there.
        shut = {'MainActivity.java': 'if (update)', 'screens/MoreScreen.java': 'AutoUpdate.known(app) != null', 'screens/HealthScreen.java': '',
                'screens/settings/PhoneScreen.java': '!Delivery.STORE', 'screens/settings/ExpertScreen.java': '!Delivery.STORE',
                'screens/HelpTreeScreen.java': 'return Delivery.STORE ? null : '}
        lines = [(name, line) for name, text in source.items() for line in text.splitlines()
                 if 'new UpdateScreen(' in line and 'case "UpdateScreen"' not in line]
        self.assertEqual({name for name, _ in lines}, set(shut))
        for name, line in lines:
            with self.subTest(name):
                self.assertIn(shut[name], line)
        self.assertIn('if (item != Item.UPDATE || !Delivery.STORE)', source['check/SelfCheck.java'])      # the only row that leads there
        self.assertIn('if (installer == null || Delivery.STORE) return;', source['screens/keys/ReceiveScreen.java'])
        installs = {name for name, text in source.items() if 'getPackageInstaller()' in text or 'LocalPage.APK).' in text}
        self.assertLessEqual(installs, {'update/AutoUpdate.java', 'screens/settings/UpdateScreen.java'})

    def test_finished_package_is_looked_into(self):
        names = RELEASE['contents']('arm64', tor=False)
        self.assertEqual(RELEASE['contents']('arm64') - names, {'lib/arm64-v8a/libtor.so', 'assets/licenses-tor.txt'})
        badging = "package: name='org.proxyworkbench.vpn' versionCode='4007000' versionName='4.7.0'"
        tree = 'A: android:permission="android.permission.BIND_VPN_SERVICE"'

        def look(files, badging=badging, tree=tree):
            def aapt2(command, **options):
                return mock.Mock(stdout={'badging': badging, 'xmltree': tree}[command[2]])

            with tempfile.TemporaryDirectory() as temp:
                apk = Path(temp) / 'app.apk'
                with zipfile.ZipFile(apk, 'w') as archive:
                    for name in sorted(files):
                        archive.writestr(name, b'x')
                return check_recipe.check_apk(apk, 'aapt2', 'v4.7.0', runner=aapt2)

        self.assertEqual(look(names), len(names))
        for label, files, extra, pattern in (
            ('Tor', names | {'lib/arm64-v8a/libtor.so'}, {}, 'libtor'),
            ('a missing file', names - {'classes.dex'}, {}, 'classes.dex'),
            ('version', names, {'badging': badging.replace('4.7.0', '4.5.0')}, 'not 4.7.0'),
            ('may install', names, {'tree': tree + ' android.permission.REQUEST_INSTALL_PACKAGES'}, 'must not have'),
            ('daily look', names, {'tree': tree + ' ".UpdateJob"'}, 'must not have'),
        ):
            with self.subTest(label), self.assertRaisesRegex(ValueError, pattern):
                look(files, **extra)


if __name__ == '__main__':
    unittest.main()
