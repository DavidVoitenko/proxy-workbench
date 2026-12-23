"""Check tap compatibility, plus an opt-in offline upgrade of two local macOS builds."""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.project import test_package_managers_catalog as fixtures

catalog = fixtures.catalog
pm = catalog.pm


class TapUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.job = fixtures.CatalogTests()
        self.addCleanup(lambda: self.assertTrue(self.job.doCleanups()))
        self.job.setUp()

    def omit(self, arch, version):
        manifest = self.job.release.dist / f'{pm.PRODUCT}-{version}-macos-{arch}.manifest.json'
        manifest.unlink()

    def test_partial_build_cannot_replace_both_architectures(self):
        job = self.job
        job.install_first()
        original = fixtures.contents(job.tap)
        job.build(fixtures.NEXT)
        self.omit('x86_64', fixtures.NEXT)
        job.run_cli(job.next, fixtures.NEXT, *job.both, '--previous', job.first, failure='x86_64')
        self.assertFalse(job.next.exists())
        self.assertEqual(fixtures.contents(job.tap), original)
        job.run_cli(job.next, fixtures.NEXT, '--bucket', job.bucket, '--previous', job.first)

    def test_unknown_or_ambiguous_previous_urls_stop_staging(self):
        job = self.job
        job.install_first()
        previous = (job.tap / fixtures.CASK).read_text()
        job.build(fixtures.NEXT)
        for replacement in ('unknown', 'arm64'):
            with self.subTest(replacement=replacement):
                altered = previous.replace('x86_64', replacement)
                (job.tap / fixtures.CASK).write_bytes(altered.encode())
                kit = job.first.parent / replacement
                catalog.write_bundle(kit, {f'homebrew-tap/{fixtures.CASK}': altered}, {'version': fixtures.FIRST})
                job.run_cli(job.next, fixtures.NEXT, '--tap', job.tap, '--previous', kit,
                            failure='Cannot determine previous Homebrew architectures')
                self.assertFalse(job.next.exists())

    def test_retaining_one_architecture_is_supported(self):
        job = self.job
        self.omit('arm64', fixtures.FIRST)
        job.install_first()
        job.build(fixtures.NEXT)
        self.omit('arm64', fixtures.NEXT)
        report = job.run_cli(job.next, fixtures.NEXT, *job.both, '--previous', job.first)
        self.assertEqual(list(report['targets']['homebrew']['artifacts']), ['x86_64'])

    def test_single_architecture_can_expand_but_cannot_switch(self):
        job = self.job
        self.omit('x86_64', fixtures.FIRST)
        job.install_first()
        job.build(fixtures.NEXT)
        args = [*job.both, '--previous', job.first]
        expanded = job.run_cli(job.next, fixtures.NEXT, *args)
        self.assertEqual(set(expanded['targets']['homebrew']['artifacts']), set(pm.MAC_ARCHES))
        self.omit('arm64', fixtures.NEXT)
        job.run_cli(job.release.out, fixtures.NEXT, *args, failure='arm64')
        self.assertFalse(job.release.out.exists())


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('PWB_TEST_BREW_UPGRADE') == '1',
                     'requires two explicitly pinned local macOS builds and Homebrew')
class BrewUpgradeTests(unittest.TestCase):
    """Only run with trusted, locally built images. No catalog files are executed."""

    def setUp(self):
        import pwd

        self.assertNotEqual(os.geteuid(), 0)
        self.assertFalse(Path('/etc/homebrew/brew.env').exists(), 'System settings can override offline mode')
        brew = shutil.which('brew')
        self.assertIsNotNone(brew, 'Homebrew is required on PATH')
        source = Path(brew).resolve()
        library = source.parents[1] / 'Library/Homebrew'
        self.assertTrue((library / 'vendor/portable-ruby/current/bin/ruby').is_file())
        # Homebrew's own extraction sandbox needs a prefix outside Documents.
        root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pwb-brew-', dir='/private/tmp')))
        self.root = root
        self.brew = root / 'prefix/bin/brew'
        self.tap = root / 'prefix/Library/Taps/local/homebrew-pwb/Casks'
        self.app = root / 'apps' / pm.APP_BUNDLE
        self.token = f'local/pwb/{pm.PRODUCT}'
        for directory in ('prefix/bin', 'home', 'tmp', 'apps', 'cache/downloads',
                          'prefix/Library/Taps/homebrew/homebrew-core', 'prefix/Library/Taps/homebrew/homebrew-cask'):
            (root / directory).mkdir(parents=True)
        self.tap.mkdir(parents=True)
        shutil.copy2(source, self.brew)
        shutil.copytree(library, root / 'prefix/Library/Homebrew', symlinks=True)
        user = pwd.getpwuid(os.geteuid()).pw_name
        blocked = 'http://127.0.0.1:1'
        self.env = {
            'HOME': root / 'home', 'CFFIXED_USER_HOME': root / 'home', 'TMPDIR': root / 'tmp',
            'USER': user, 'LOGNAME': user, 'LANG': 'en_US.UTF-8', 'NONINTERACTIVE': '1',
            'PATH': f'{root}/prefix/bin:/usr/bin:/bin:/usr/sbin:/sbin',
            'HOMEBREW_TEMP': root / 'tmp', 'HOMEBREW_CACHE': root / 'cache', 'HOMEBREW_LOGS': root / 'logs',
            'HOMEBREW_CASK_OPTS': f'--appdir={root}/apps',
            'HOMEBREW_NO_INSTALL_FROM_API': '1', 'HOMEBREW_NO_AUTO_UPDATE': '1', 'HOMEBREW_NO_GITHUB_API': '1',
            'HOMEBREW_NO_INSTALL_CLEANUP': '1', 'HOMEBREW_NO_ANALYTICS': '1', 'HOMEBREW_NO_AUTOREMOVE': '1',
            'HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK': '1', 'HOMEBREW_ARTIFACT_DOMAIN': blocked,
            'HOMEBREW_ARTIFACT_DOMAIN_NO_FALLBACK': '1', 'GIT_ALLOW_PROTOCOL': 'file',
            'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
            'https_proxy': blocked, 'http_proxy': blocked, 'all_proxy': blocked}
        self.assertEqual(self.command(self.brew, '--prefix'), str(root / 'prefix'))
        self.assertEqual(self.command(self.brew, '--caskroom'), str(root / 'prefix/Caskroom'))
        self.assertEqual(self.command(self.brew, '--cache'), str(root / 'cache'))

    def command(self, *cmd):
        result = subprocess.run(cmd, cwd=self.root, env=self.env, timeout=120, stdin=subprocess.DEVNULL,
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, f'{cmd}: {result.stderr[-1500:]} {result.stdout[-500:]}')
        return result.stdout.strip()

    def image(self, key):
        path = pm._regular_file(Path(os.environ[key]), 'trusted local disk image')
        arch = platform.machine()
        self.assertIn(arch, pm.MAC_ARCHES)
        version = re.fullmatch(rf'proxy-workbench-([0-9]+\.[0-9]+\.[0-9]+(?:b[0-9]+)?)-macos-{arch}\.dmg',
                               path.name)
        self.assertIsNotNone(version, path.name)
        digest = pm._strict(os.environ[key + '_SHA256'], pm.SHA256_RE, 'local disk image pin')
        url = pm.release_url(version[1], path.name)
        cached = self.root / 'cache/downloads' / f'{catalog.sha(url.encode())}--{path.name}'
        shutil.copyfile(path, cached)
        self.assertEqual(pm.desktop.sha256_file(cached), digest)
        return version[1], {arch: {'name': path.name, 'sha256': digest}}

    def install(self, action, version, images):
        cask = pm.render_homebrew(version, images, pm.project_facts())['homebrew/proxy-workbench.rb']
        # Drop the release-only signature claim. The temporary cask is never exported.
        source = '# Local installation test only\n' + cask[cask.index('cask "proxy-workbench"'):]
        (self.tap / 'proxy-workbench.rb').write_text(source)
        self.command(self.brew, action, '--cask', f'--appdir={self.app.parent}', self.token)
        if action == 'install':
            self.addCleanup(self.remove_app)
        info = json.loads(self.command(self.brew, 'info', '--json=v2', '--cask', self.token))['casks']
        self.assertEqual(len(info), 1)
        cask = info[0]
        self.assertEqual(cask['full_token'], self.token)
        self.assertEqual(cask['sha256'], images[platform.machine()]['sha256'])
        self.assertEqual(cask['artifacts'], [{'app': [pm.APP_BUNDLE], 'target': str(self.app)}])
        for field in ('version', 'installed', 'bundle_version', 'bundle_short_version'):
            self.assertEqual(cask[field], version, field)
        self.assertFalse(cask['outdated'])
        self.command('/usr/bin/codesign', '--verify', '--deep', '--strict', self.app)
        self.assertTrue(self.command('/usr/bin/xattr', '-p', 'com.apple.quarantine', self.app))
        print(f'Homebrew {action} verified for {version}', flush=True)

    def test_install_upgrade_launch_and_remove(self):
        old = self.image('PWB_BREW_OLD')
        new = self.image('PWB_BREW_NEW')
        self.assertGreater(pm.desktop.compare_versions(new[0], old[0]), 0)
        self.install('install', *old)
        self.install('upgrade', *new)
        self.assertFalse((self.root / 'prefix/Caskroom' / pm.PRODUCT / old[0]).exists())
        launcher = self.app / 'Contents/MacOS' / pm.APP_NAME
        self.assertTrue(launcher.resolve(strict=True).is_relative_to(self.app))
        profile = ('(version 1)(allow default)(deny network*)(deny file-write*)'
                   f'(allow file-write* (subpath "{self.root}/home")(subpath "{self.root}/tmp")'
                   '(literal "/dev/null"))(deny process-exec (literal "/usr/bin/sudo"))')
        sandbox = ['/usr/bin/sandbox-exec', '-p', profile]
        self.command(*sandbox, '/usr/sbin/spctl', '--assess', '--type', 'execute', self.app)
        output = self.command(*sandbox, launcher, '--version')
        self.assertEqual(output, f'{pm.APP_NAME} {new[0]}')

    def remove_app(self):
        self.command(self.brew, 'uninstall', '--cask', self.token)
        self.assertFalse(os.path.lexists(self.app))
        self.assertFalse(os.path.lexists(self.root / 'prefix/Caskroom' / pm.PRODUCT))
        print('Homebrew removal verified', flush=True)
