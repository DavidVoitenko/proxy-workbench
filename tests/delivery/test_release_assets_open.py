"""The files of a release: kit, AppImages, public update keys and publication order. Offline."""
from contextlib import redirect_stderr, redirect_stdout
from fnmatch import fnmatchcase
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.request
import zipfile

from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.base.branding import PRODUCT_VERSION
from tests.base import test_winrelease214 as windows

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import build_appimage_release as appimage
    import build_linux_appimage
    import build_portable
    import ci_appimage
    import review_release_reports as reports
    import verify_release
    from tests.desktop.test_build_portable import COMPONENT

WORKFLOW = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
JOBS = dict(re.findall(r'^  ([a-z0-9-]+):\n(.*?)(?=^  [a-z0-9-]+:\n|\Z)', WORKFLOW.split('\njobs:\n', 1)[1], re.M | re.S))
BUILDERS = ('source-archive', 'python-package', 'windows-desktop', 'macos-desktop', 'linux-desktop', 'android-apk')
KEYS = dict(ASSET_PUBLIC_KEY='aa' * 32, ASSET_PUBLIC_KEY_SHA256='bb' * 32,
            UPDATE_PUBLIC_KEY='cc' * 32, UPDATE_PUBLIC_KEY_SHA256='dd' * 32)
# The assets of the published release, copied from GitHub on 22 December 2026.
RELEASE_333 = {
    'proxy-workbench-3.3.3-macos-arm64.dmg', 'proxy-workbench-3.3.3-macos-arm64.manifest.json',
    'proxy-workbench-3.3.3-macos-arm64.zip', 'proxy-workbench-3.3.3-macos-x86_64.dmg',
    'proxy-workbench-3.3.3-macos-x86_64.manifest.json', 'proxy-workbench-3.3.3-macos-x86_64.zip',
    'proxy-workbench-3.3.3-windows-x64-portable.zip', 'proxy-workbench-3.3.3-windows-x64-portable.zip.sha256',
    'proxy-workbench-3.3.3-windows-x64-setup.exe', 'proxy-workbench-3.3.3-windows-x64-setup.exe.sha256',
    'proxy-workbench-3.3.3-windows-x64.manifest.json', 'proxy-workbench-3.3.3-windows-x64.manifest.json.sha256',
    'proxy-workbench-cli.exe', 'proxy-workbench-cli.exe.sha256', 'proxy-workbench-gui.exe',
    'proxy-workbench-gui.exe.sha256', 'proxy-workbench-v3.3.3.tar.gz', 'proxy-workbench-v3.3.3.tar.gz.sha256',
    'proxy_workbench-3.3.3-py3-none-any.whl', 'proxy_workbench-3.3.3-py3-none-any.whl.sha256',
    'SHA256SUMS-macos-arm64', 'SHA256SUMS-macos-x86_64',
    'workbench-vpn-3.3.3-android-arm64.apk', 'workbench-vpn-3.3.3-android-arm64.apk.sha256'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def shell(job, name):
    step = JOBS[job].split(f'      - name: {name}\n', 1)[1].split('\n      - ', 1)[0]
    return '\n'.join(line[10:] for line in step.split('        run: |\n', 1)[1].splitlines())


class ReleaseInventory(unittest.TestCase):
    def added(self, version):
        base = f'proxy-workbench-{version}'
        names = {f'{base}-windows-x64-portable-kit.zip', f'{base}-linux-x86_64.AppImage', f'{base}-linux-arm64.AppImage'}
        return names | {name + '.sha256' for name in names}

    def phones(self, version):
        """The packages for older phones and boxes and for Chromebooks."""
        apks = {f'workbench-vpn-{version}-android-{kind}.apk' for kind in ('armv7', 'x86_64') if int(version.split('.')[0]) >= 4}
        return apks | {name + '.sha256' for name in apks}

    def arm(self, version):
        """The programs for Windows on ARM."""
        names = {f'proxy-workbench-{version}-windows-arm64-{kind}' for kind in ('setup.exe', 'portable.zip')}
        return names | {name + '.sha256' for name in names} if tuple(map(int, version.split('.'))) >= (4, 8, 0) else set()

    def packages(self, version):
        """The Linux program as a package of the system."""
        names = {f'proxy-workbench_{version}_amd64.deb', f'proxy-workbench_{version}_arm64.deb',
                 f'proxy-workbench-{version}-1.x86_64.rpm', f'proxy-workbench-{version}-1.aarch64.rpm'}
        return names | {name + '.sha256' for name in names} if tuple(map(int, version.split('.'))) >= (4, 8, 0) else set()

    def test_the_packages_for_linux_begin_with_4_8(self):
        for tag in ('v4.7.0', 'v4.7.9', 'v4.8.0rc1'):
            self.assertFalse(origin.includes_linux_packages(tag), tag)
            self.assertFalse([name for name in origin.asset_names(tag) if re.search(r'\.(?:deb|rpm)', name)], tag)
        for version in ('4.8.0', '5.0.0'):
            tag = 'v' + version
            self.assertEqual({name for name in origin.asset_names(tag) if re.search(r'\.(?:deb|rpm)', name)}, self.packages(version))
            self.assertLessEqual(self.packages(version), origin.asset_names(tag, ['linux']))
            self.assertEqual({reports._group(name) for name in self.packages(version)}, {'linux'})

    def test_the_builder_of_the_linux_packages_uses_the_same_names(self):
        builder = ROOT / 'packaging/linux_packages/build.py'
        if not builder.is_file():
            self.skipTest('packaging/linux_packages/build.py comes with the branch new48/linux')
        text, arches = builder.read_text(encoding='utf-8'), runpy.run_path(str(builder))['ARCHES']
        self.assertIn("f'proxy-workbench_{version}_{ARCHES[arch][0]}.deb'", text)
        self.assertIn("f'proxy-workbench-{version}-1.{ARCHES[arch][1]}.rpm'", text)
        self.assertEqual(set(arches), set(origin.LINUX_ARCHES))
        for arch, (deb, rpm, *_) in arches.items():
            self.assertEqual(origin.linux_packages('4.8.0', arch), (f'proxy-workbench_4.8.0_{deb}.deb', f'proxy-workbench-4.8.0-1.{rpm}.rpm'))

    def test_linux_packages_are_taken_only_complete_and_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            source, dist = Path(temp, 'packages'), Path(temp, 'dist')

            def fill():
                shutil.rmtree(source, ignore_errors=True)
                shutil.rmtree(dist, ignore_errors=True)
                source.mkdir()
                dist.mkdir()
                for name in self.packages('4.8.0'):
                    if not name.endswith('.sha256'):
                        body = (b'!<arch>\n' if name.endswith('.deb') else b'\xed\xab\xee\xdb') + name.encode()
                        (source / name).write_bytes(body)
                        (source / (name + '.sha256')).write_bytes(f'{sha(body)}  {name}\n'.encode('ascii'))

            fill()
            self.assertEqual(len(appimage.take_packages(source, dist, '4.8.0')), 4)
            self.assertEqual({path.name for path in dist.iterdir()}, self.packages('4.8.0'))
            deb, rpm = 'proxy-workbench_4.8.0_amd64.deb', 'proxy-workbench-4.8.0-1.aarch64.rpm'
            for spoil, said in ((lambda: (source / deb).unlink(), 'exactly one'), (lambda: (source / 'more.deb').write_bytes(b''), 'exactly one'),
                                (lambda: (source / deb).write_bytes(b'!<arch>\nother'), 'checksum'),
                                (lambda: (source / rpm).write_bytes(b'not a package'), 'of its kind'),
                                (lambda: (dist / deb).write_bytes(b'mine'), 'already exists')):
                fill()
                spoil()
                with self.assertRaisesRegex(appimage.ReleaseError, said):
                    appimage.take_packages(source, dist, '4.8.0')

    def test_the_files_for_windows_on_arm_begin_with_4_8(self):
        for tag in ('v4.6.1', 'v4.7.0', 'v4.7.9', 'v4.8.0rc1'):
            self.assertFalse(origin.includes_windows_arm(tag), tag)
            self.assertFalse([name for name in origin.asset_names(tag) if 'windows-arm64' in name], tag)
            self.assertNotIn('windows-arm64', origin.platforms_for_tag(tag))
        for version in ('4.8.0', '4.10.0', '5.0.0'):
            tag = 'v' + version
            self.assertEqual({name for name in origin.asset_names(tag) if 'windows-arm64' in name}, self.arm(version))
            self.assertEqual(origin.asset_names(tag, ['windows-arm64']), self.arm(version))
            self.assertFalse(origin.asset_names(tag, ['windows-x64']) & self.arm(version))
            self.assertEqual(origin.platforms_for_tag(tag), origin.PLATFORMS)
        # The names for x64 are in links and in the programs that people have: they never change.
        x64 = {name.replace('4.7.0', '4.8.0') for name in origin.asset_names('v4.7.0', ['windows-x64'])}
        self.assertEqual(origin.asset_names('v4.8.0', ['windows-x64']), x64)

    def test_published_releases_keep_their_exact_files(self):
        self.assertEqual(origin.asset_names('v3.3.3'), RELEASE_333)
        without_android = {name.replace('3.3.3', '3.3.2') for name in RELEASE_333 if not name.startswith('workbench-vpn')}
        self.assertEqual(origin.asset_names('v3.3.2'), without_android)
        for tag in ('v3.1.0', 'v3.3.3', 'v3.3.3rc1', 'v3.3.4b1', 'v3.4.0rc2', 'v4.0.0a1'):
            self.assertFalse(origin.includes_portable(tag), tag)
            self.assertFalse(origin.asset_names(tag) & self.added(tag[1:]), tag)

    def test_next_stable_release_adds_the_kit_and_both_appimages(self):
        for version in ('3.3.4', '3.4.0', '10.0.0'):
            tag = 'v' + version
            self.assertTrue(origin.includes_portable(tag))
            older = {name.replace('3.3.3', version) for name in RELEASE_333}
            self.assertEqual(origin.asset_names(tag), older | self.added(version) | self.phones(version) | self.arm(version) | self.packages(version))
            for kind in ('armv7', 'x86_64'):
                self.assertEqual(origin.asset_names(tag, ['android-' + kind]), {name for name in self.phones(version) if kind in name})
            linux = origin.asset_names(tag, ['linux'])
            self.assertEqual({name for name in linux if '.AppImage' in name},
                             {name for name in self.added(version) if '.AppImage' in name})
            kit = build_portable.kit_names(version)[0]
            self.assertLessEqual({kit, kit + '.sha256'}, origin.asset_names(tag, ['windows-x64']))
            self.assertFalse(origin.asset_names(tag, ['macos-arm64', 'android-arm64']) & self.added(version))
        with self.assertRaises(origin.VerificationError):
            origin.includes_portable('v3.4')
        with self.assertRaises(ValueError):
            origin.appimage_name('3.4.0', 'aarch64')

    def release(self, tag, digests, uploader='github-actions[bot]'):
        return dict(tag_name=tag, draft=False, assets=[
            dict(name=name, state='uploaded', uploader=dict(login=uploader), digest='sha256:' + digest)
            for name, digest in digests.items()])

    def digests(self, tag, *extra):
        found = {name: sha(name.encode()) for name in (*origin.asset_names(tag), *extra)}
        return dict(found, **{origin.INDEX: sha(origin.checksum_bytes(found))})

    def test_installed_program_understands_packages_added_after_it(self):
        newer = 'v9999.0.0'
        digests = self.digests(newer, 'proxy-workbench-9999.0.0-new-kind.pkg')
        self.assertEqual(origin._release_digests(newer, self.release(newer, digests)), (digests, None))
        # The build workflow itself must know every file it publishes.
        with self.assertRaises(origin.VerificationError):
            origin._release_digests(newer, self.release(newer, digests), preparing=True)

        def refused(code, changed, **options):
            with self.assertRaises(origin.VerificationError) as error:
                origin._release_digests(newer, self.release(newer, changed, **options))
            self.assertEqual(error.exception.code, code)

        refused('mismatch', dict(digests, **{'proxy-workbench-9999.0.0-new-kind.pkg': '0' * 64}))
        refused('mismatch', dict(digests, **{'not-in-the-index.zip': '0' * 64}))
        refused('incomplete', {k: v for k, v in digests.items() if not k.endswith('.AppImage')})
        refused('uploader', digests, uploader='someone')
        for name in ('../escape.zip', '--pattern', 'folder/file.zip', '.hidden', 'line\nbreak', ''):
            refused('incomplete', self.digests(newer, name))

    def test_router_package_attached_by_hand_does_not_spoil_the_release(self):
        """4.6.0 got this package after its index. Every check of the release then said that its files are unexpected."""
        tag = 'v4.6.0'
        package = f'luci-app-proxy-workbench_{tag[1:]}-r1_all.ipk'
        digests = self.digests(tag)

        def found(name, uploader='somebody', **options):
            release = self.release(tag, digests)
            release['assets'] += self.release(tag, {name: '0' * 64}, uploader)['assets']
            return origin._release_digests(tag, release, **options)[0]

        for installed in ('4.5.0', '4.6.0', '4.7.0'):
            with self.subTest(installed=installed), patch.object(origin, 'PRODUCT_VERSION', installed):
                new = f'luci-app-proxy-workbench-{tag[1:]}-r1.apk'          # OpenWrt 25
                for name in (package, package + '.sha256', new, new + '.sha256'):
                    self.assertEqual(found(name), digests)
                    self.assertNotIn(name, found(name, preparing=True))
                    self.assertNotIn(name, origin.asset_names(tag))         # nothing vouches for it or fetches it
                for name in (package.replace('4.6.0', '4.5.0'), new.replace('4.6.0', '4.5.0'), package + '.exe', new + '.exe', 'x' + package, 'proxy-workbench-4.6.0-extra.zip'):
                    with self.assertRaises(origin.VerificationError):
                        found(name)
        with patch.object(origin, 'PRODUCT_VERSION', '4.6.0'), self.assertRaises(origin.VerificationError):
            found(package, 'github-actions[bot]')                   # a build of the release has to be in its index

    def test_known_and_older_versions_stay_strict(self):
        for tag in ('v3.3.2', 'v3.3.3', 'v' + PRODUCT_VERSION):
            digests = self.digests(tag, 'unexpected.zip')
            with self.assertRaises(origin.VerificationError) as error:
                origin._release_digests(tag, self.release(tag, digests))
            self.assertEqual(error.exception.code, 'incomplete')
        with patch.object(origin, 'PRODUCT_VERSION', 'development'):
            tag = 'v9999.0.0'
            self.assertEqual(origin._release_digests(tag, self.release(tag, self.digests(tag)))[0], self.digests(tag))
            with self.assertRaises(origin.VerificationError):
                origin._release_digests(tag, self.release(tag, self.digests(tag, 'extra.zip')))


class ReleaseWorkflow(unittest.TestCase):
    def patterns(self, job, tag):
        """Every upload list of a job, with the matrix value of the macOS job expanded."""
        lists = re.findall(r'^ +(?:subject-path|path|files): \|\n((?: {12}(?:dist/|\$\{\{ needs).+\n)+)', JOBS[job], re.M)
        # A line that the workflow takes only for a release with the files for Windows on ARM or with the packages for Linux.
        only = r"\$\{\{ needs\.source-archive\.outputs\.(\w+) == 'true' && '(dist/[^']+)' \|\| '' \}\}"
        wanted = dict(windows_arm64=origin.includes_windows_arm(tag), linux_packages=origin.includes_linux_packages(tag))
        lists = [[re.sub(only, lambda found: found[2] if wanted[found[1]] else '', line.strip()).removeprefix('dist/')
                  for line in found.splitlines()] for found in lists]
        lists = [[line for line in found if line] for found in lists]
        arches = ('arm64', 'x86_64') if job == 'macos-desktop' else ('',)
        return [[line.replace('${{ matrix.arch }}', arch) for arch in arches for line in found
                 if not line.endswith('notes.md')] for found in lists]

    def made_by(self, job, tag):
        """What a job leaves in its own dist folder, named by the inventory."""
        linux = origin.asset_names(tag, ['linux'])
        return {'source-archive': {name for name in linux if '.tar.gz' in name},
                'python-package': {name for name in linux if '.whl' in name},
                'linux-desktop': {name for name in linux if re.search(r'\.(?:AppImage|deb|rpm)', name)},
                'windows-desktop': origin.asset_names(tag, ['windows-x64', 'windows-arm64']),
                'macos-desktop': origin.asset_names(tag, ['macos-arm64', 'macos-x86_64']),
                'android-apk': origin.asset_names(tag, ['android-arm64', 'android-armv7', 'android-x86_64'])}[job]

    def test_jobs_upload_exactly_the_inventory_of_the_tag(self):
        for tag in ('v3.3.4', 'v3.4.0', 'v3.4.0b1', 'v4.0.0', 'v4.4.0', 'v4.5.0', 'v4.8.0', 'v5.0.0b1'):
            total = []
            for job in BUILDERS:
                made = self.made_by(job, tag)
                if not made:  # a preview has no kit, AppImage or APK, and the job is skipped
                    self.assertIn(job, ('linux-desktop', 'android-apk'))
                    continue
                total.extend(made)
                attested, staged, attached = self.patterns(job, tag)
                self.assertEqual(attested, attached, job)
                self.assertEqual(attested, staged, job)
                # fail_on_unmatched_files stops the job on a pattern without a file.
                for pattern in attached:
                    self.assertTrue([name for name in made if fnmatchcase(name, pattern)], f'{tag} {job}: {pattern}')
                self.assertEqual({name for name in made if any(fnmatchcase(name, p) for p in attached)}, made)
            self.assertEqual(sorted(total), sorted(origin.asset_names(tag)))
        self.assertEqual({name.replace('4.4.0', '4.5.0') for name in origin.asset_names('v4.4.0')},
                         origin.asset_names('v4.5.0'))

    def test_every_kind_of_android_package_is_built_and_missed_when_it_is_not(self):
        job = JOBS['android-build']
        self.assertIn('ABIS: arm64-v8a armeabi-v7a x86_64\n', job)
        self.assertIn('for kind in arm64 armv7 x86_64; do test -s "dist/workbench-vpn-${TAG#v}-android-$kind.apk"; done', job)
        self.assertIn('for kind in arm64 armv7 x86_64; do sha256sum --check --strict '
                      '"workbench-vpn-${TAG#v}-android-$kind.apk.sha256"; done', JOBS['android-apk'])

    def test_a_release_becomes_the_latest_one_only_when_it_is_complete(self):
        steps = re.findall(r'uses: softprops/action-gh-release@[0-9a-f]{40}  # v\d+\.\d+\.\d+\n        with:\n((?: {10}.+\n)+)', WORKFLOW)
        self.assertEqual(len(steps), WORKFLOW.count('softprops/action-gh-release@'))
        for step in steps:
            self.assertIn("          make_latest: 'false'\n", step)
        last = JOBS['release-checksums']
        self.assertEqual(WORKFLOW.count('--latest'), 1)
        self.assertLess(last.index('proxy_workbench.release_provenance "$TAG"'), last.index('--latest'))

    @unittest.skipIf(os.name == 'nt', 'the job runs on Linux')
    def test_an_older_tag_never_takes_the_place_of_a_newer_release(self):
        with tempfile.TemporaryDirectory() as folder:
            program, log = Path(folder, 'gh'), Path(folder, 'log')
            program.write_text('#!/bin/sh\necho "$@" >> "$LOG"\n[ "$1" = release ] || echo "$LATEST"\n')
            program.chmod(0o755)
            for latest, tag, moved in (('v3.3.3', 'v4.0.0', True), ('v3.9.0', 'v3.10.0', True),
                                       ('v4.0.0', 'v4.0.0', True), ('v4.0.0', 'v3.3.4', False)):
                log.write_text('')
                env = {**os.environ, 'PATH': folder + os.pathsep + os.environ['PATH'], 'LOG': str(log), 'LATEST': latest,
                       'TAG': tag, 'GITHUB_REPOSITORY': 'owner/name'}
                subprocess.run(['bash', '-e', '-c', shell('release-checksums', 'Make the complete release the latest one')],
                               env=env, check=True)
                calls = ['api repos/owner/name/releases/latest --jq .tag_name']
                self.assertEqual(log.read_text().splitlines(),
                                 calls + [f'release edit {tag} --repo owner/name --latest'] * moved, (latest, tag))

    def test_common_job_waits_for_the_appimages_only_when_the_version_has_them(self):
        gate = JOBS['python-package-and-desktop-release']
        condition = ' '.join(gate.split('    if: >-\n', 1)[1].split('    runs-on:', 1)[0].split())
        for expected in ("needs.source-archive.outputs.portable == 'true' && needs.linux-desktop.result == 'success'",
                         "needs.source-archive.outputs.portable == 'false' && needs.linux-desktop.result == 'skipped'"):
            self.assertIn(expected, condition)
        self.assertIn('linux-desktop', gate.split('needs: [', 1)[1].split(']', 1)[0])
        self.assertIn('REVIEWED_LINUX: ${{ needs.linux-desktop.outputs.linux }}', gate)
        self.assertIn("${{ needs.source-archive.outputs.portable == 'true' && 'staged/reviewed-linux/*' || '' }}", gate)
        self.assertLess(gate.index('--verify-staged'), gate.index('staged/reviewed-linux/'))

    @unittest.skipIf(os.name == 'nt', 'the job runs on Linux')
    def test_held_or_preview_release_never_becomes_latest_for_older_clients(self):
        step = shell('release-checksums', 'Make the complete release the latest one')
        stub = """gh() {
            if [ "$1" = api ]; then echo v4.4.0; else echo "promotion"; fi
        }
        """
        for tag, share, expected in (('v4.5.0', 'stop', ''), ('v4.5.0rc1', '', ''),
                                     ('v4.5.0', '5', 'promotion'), ('v4.5.0', '', 'promotion')):
            with self.subTest(tag=tag, share=share):
                env = dict(TAG=tag, GITHUB_REPOSITORY='owner/name', PWB_ROLLOUT=share)
                result = subprocess.run(['bash', '-e', '-c', stub + step], env=env, check=True,
                                        capture_output=True, text=True, timeout=5)
                self.assertEqual(result.stdout.strip(), expected)
        self.assertIn('PWB_ROLLOUT: ${{ vars.PWB_ROLLOUT }}', JOBS['release-checksums'])

    def test_program_runs_apart_from_the_job_with_write_access(self):
        build, attach = JOBS['linux-appimage'], JOBS['linux-desktop']
        self.assertIn('    permissions:\n      contents: read\n    strategy:', build)
        self.assertNotIn('secrets.', build)
        self.assertNotIn('softprops/', build)
        self.assertNotIn('pip install', attach)
        self.assertLess(attach.index('build_appimage_release.py --verify dist'), attach.index('--release-group linux'))
        self.assertLess(attach.index('--release-group linux'), attach.index('actions/attest@'))
        self.assertLess(attach.index('actions/attest@'), attach.index('softprops/'))
        self.assertEqual(re.findall(r'^            arch: (\w+)$', build, re.M), list(origin.LINUX_ARCHES))

    def test_the_linux_packages_come_from_the_launched_appimage(self):
        build, attach = JOBS['linux-appimage'], JOBS['linux-desktop']
        self.assertLess(build.index('build_appimage_release.py --dist dist'), build.index('packaging/linux_packages/build.py --appimage dist/*.AppImage'))
        self.assertLess(attach.index('pattern: linux-packages-*'), attach.index('--packages packages'))
        self.assertLess(attach.index('--packages packages'), attach.index('actions/attest@'))
        for job in (build, attach):
            for step in re.split(r'\n      - ', job):
                if 'linux-packages-' in step or 'linux_packages/' in step:
                    self.assertIn("if: needs.source-archive.outputs.linux_packages == 'true'", step)

    def test_defender_looks_before_anything_is_called_complete(self):
        windows, look, gate, sums = (JOBS[name] for name in ('windows-desktop', 'defender', 'python-package-and-desktop-release', 'release-checksums'))
        # The Windows files are looked at before the first of them can be downloaded, the ones for ARM with them.
        self.assertLess(windows.index('--stage arm64'), windows.index('packaging/scan_defender.py dist'))
        self.assertLess(windows.index('packaging/scan_defender.py dist'), windows.index('actions/attest@'))
        self.assertLess(windows.index('packaging/scan_defender.py dist'), windows.index('softprops/'))
        self.assertIn("if: runner.environment == 'github-hosted'\n        timeout-minutes: 15\n        run: python packaging/scan_defender.py", windows)
        for job in BUILDERS:
            self.assertIn(job, look.split('needs: [', 1)[1].split(']', 1)[0].split(', '))
        self.assertNotIn('contents: write', look)
        self.assertNotIn('secrets.', look)
        self.assertNotIn('continue-on-error', look + windows)
        self.assertIn('run: python packaging/scan_defender.py files --result defender.json', look)
        self.assertIn('defender', gate.split('needs: [', 1)[1].split(']', 1)[0].split(', '))
        self.assertIn("needs.defender.result == 'success'", gate.split('runs-on:', 1)[0])
        # The common list is made only for the bytes that Defender has seen.
        self.assertIn('--scanned defender/defender.json', sums)

    def test_stop_also_gates_the_registry_publishers(self):
        for job in ('pypi-publish', 'container-image', 'container-index'):
            with self.subTest(job=job):
                header = JOBS[job].partition('    runs-on:')[0]
                self.assertIn("&& vars.PWB_ROLLOUT != 'stop'", ' '.join(header.split()))

    @unittest.skipIf(os.name == 'nt', 'the job runs on Linux')
    def test_preview_container_keeps_its_version_tag_only(self):
        stub = """docker() { if [ "$3" = create ]; then echo "$@"; fi; }
        jq() { echo "$DIGEST"; }
        sha256sum() { echo "${DIGEST#sha256:}  -"; }
        """
        step = shell('container-index', 'Publish and verify the attested digest')
        for tag, latest in [('v4.5.0rc1', False), ('v4.5.0', True)]:
            env = dict(TAG=tag, IMAGE='test/image', DIGEST='sha256:' + '0' * 64)
            result = subprocess.run(['bash', '-e', '-c', stub + step], env=env, check=True,
                                    capture_output=True, text=True, timeout=5)
            self.assertIn('test/image:' + tag[1:], result.stdout)
            self.assertEqual('test/image:latest' in result.stdout, latest)

    def test_ci_and_the_release_use_the_same_appimage_runtime(self):
        ci = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        if 'type2-runtime' in ci:
            release, = set(re.findall(r'type2-runtime/releases/download/([^/]+)/', ci))
            pins = dict(re.findall(r'runtime: (\w+)\s+sha256: ([0-9a-f]{64})', ci))
            self.assertEqual(pins, appimage.RUNTIMES[release])
            self.assertEqual(release, next(iter(appimage.RUNTIMES)))
        for pins in appimage.RUNTIMES.values():
            self.assertEqual(pins.keys(), appimage.RELEASE_ARCH.keys())

    def test_pypi_runs_although_optional_signing_jobs_were_skipped(self):
        job = JOBS['pypi-publish']
        condition = ' '.join(job.split('    if: >-\n', 1)[1].split('    needs:', 1)[0].split())
        # Without a status function GitHub adds success(), which looks at every
        # ancestor, including the SignPath jobs that an unsigned release skips.
        self.assertTrue(condition.startswith("!cancelled() && needs.python-package-and-desktop-release.result == 'success'"))
        for part in ("github.event_name == 'push'", "startsWith(github.ref, 'refs/tags/v')", "vars.PUBLISH_PYPI == 'true'",
                     'github.actor == github.repository_owner', 'github.triggering_actor == github.repository_owner'):
            self.assertIn(' && ' + part, condition)
        self.assertNotIn('||', condition)
        self.assertIn('    needs: python-package-and-desktop-release\n', job)
        self.assertIn('    environment: pypi\n', job)
        self.assertIn('      id-token: write\n', job)
        for forbidden in ('secrets.', 'password:', 'user:', 'skip-existing'):
            self.assertNotIn(forbidden, job)


class PublicKeysInOfficialBuilds(unittest.TestCase):
    STEP = 'Prepare Desktop sources with the public update keys'

    @unittest.skipUnless(os.name == 'posix', 'shell step of the Linux runner')
    def run_step(self, code=0, **values):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            output, log = home / 'output', home / 'log'
            output.touch()
            tool = home / 'python'
            tool.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD|$*" >> "$LOG"\n'
                            'for last; do :; done\n'
                            'case "$*" in *--desktop-source*) mkdir "$RUNNER_TEMP/pinned-sources";; esac\n'
                            'exit "${FAIL:-0}"\n')
            tool.chmod(0o700)
            env = dict(dict.fromkeys(KEYS, ''), GITHUB_OUTPUT=str(output), LOG=str(log), RUNNER_TEMP=folder,
                       PATH=os.pathsep.join((folder, '/bin', '/usr/bin')))
            done = subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', '-c',
                                   shell('source-archive', self.STEP)], env={**env, **values}, cwd=ROOT,
                                  capture_output=True, text=True, timeout=10)
            self.assertEqual(done.returncode, code, done.stderr)
            keys = {path.name: path.read_text() for path in home.glob('*.pub')}
            calls = [line.split('|', 1) for line in log.read_text().splitlines()] if log.exists() else []
            return output.read_text(), done.stderr, keys, calls, home

    def test_without_variables_the_release_is_built_as_before(self):
        output, _, keys, calls, _ = self.run_step()
        self.assertEqual((output, keys, calls), ('pinned=false\n', {}, []))

    def test_a_missing_variable_is_named_and_stops_before_publication(self):
        for name in KEYS:
            output, error, keys, calls, _ = self.run_step(1, **{**KEYS, name: ''})
            self.assertIn(name + ' ', error)
            self.assertEqual((output, keys, calls), ('', {}, []))
        job = JOBS['source-archive']
        self.assertLess(job.index(self.STEP), job.index('softprops/action-gh-release@'))
        self.assertLess(job.index(self.STEP), job.index('actions/attest@'))

    def test_both_keys_and_their_fingerprints_are_checked_in_the_prepared_sources(self):
        output, _, keys, (stage, check), home = self.run_step(**KEYS)
        self.assertEqual(output, 'pinned=true\n')
        self.assertEqual(keys, {'assets.pub': 'aa' * 32 + '\n', 'desktop.pub': 'cc' * 32 + '\n'})
        words = stage[1].split()
        options = dict(zip(words[2::2], words[3::2]))
        self.assertEqual(words[:2], ['-B', 'packaging/build_asset_wheel.py'])
        self.assertEqual({name: Path(value).name for name, value in options.items()}, {
            '--desktop-source': 'pinned-sources', '--public-key-file': 'assets.pub', '--publisher-sha256': 'bb' * 32,
            '--desktop-key-file': 'desktop.pub', '--desktop-key-sha256': 'dd' * 32})
        self.assertEqual(Path(check[0]).name, 'pinned-sources')
        self.assertEqual(check[1], '-B -m proxy_workbench asset-catalog publishers '
                                   f'--expect-assets {"bb" * 32} --expect-desktop {"dd" * 32}')
        output, *_ = self.run_step(1, **KEYS, FAIL='1')
        self.assertEqual(output, '')

    def test_every_native_build_uses_the_prepared_sources_and_checks_the_result(self):
        fetch = 'name: pinned-desktop-sources\n          path: ${{ runner.temp }}/pinned-sources\n'
        source = ("SOURCES: ${{ needs.source-archive.outputs.pinned == 'true' && "
                  "format('{0}/pinned-sources', runner.temp) || github.workspace }}\n")
        self.assertEqual(WORKFLOW.count(source), 3)
        for job, command in (('windows-apps', '"$env:SOURCES/packaging/build_windows.py"'),
                             ('windows-desktop', '"$env:SOURCES/packaging/build_windows.py"'),
                             ('macos-desktop', '"$SOURCES/packaging/build_macos.py"')):
            text = JOBS[job]
            self.assertIn("if: needs.source-archive.outputs.pinned == 'true'\n"
                          '        uses: actions/download-artifact@', text)
            self.assertLess(text.index(fetch), text.index(source))
            self.assertLess(text.index(source), text.index(command))
            self.assertNotIn('python packaging/build_', text)
        share = JOBS['source-archive'].split('Share the prepared Desktop sources', 1)[1]
        self.assertIn(fetch, share)
        for job in ('python-package', 'windows-desktop', 'macos-desktop'):
            check = JOBS[job].split('asset-catalog publishers', 1)[1]
            self.assertIn('--expect-assets', check)
            self.assertIn('--expect-desktop', check)
        for job in ('python-package', 'linux-appimage'):
            for name in KEYS:
                self.assertIn(f'{name}: ${{{{ vars.{name} }}}}', JOBS[job])


class WindowsKit(unittest.TestCase):
    setUp = windows.SignPathReleaseTests.setUp
    stage = windows.SignPathReleaseTests.stage
    sdk = windows.SignPathReleaseTests.sdk
    compile_setup = windows.SignPathReleaseTests.compile_setup
    KIT = windows.BASE + '-portable-kit.zip'

    def release(self, *extra, folder='dist'):
        with redirect_stderr(io.StringIO()):
            return windows.build.main(['--installer', '--dist', str(self.home / folder),
                                       '--signpath-release', str(self.home), *extra])

    def prepare(self):
        self.assertEqual(windows.SignPathReleaseTests.build(self, 'setup', 'prepared'), 0)
        self.stage('setup', {windows.SETUP: (self.home / 'prepared' / windows.SETUP).read_bytes()})

    def test_kit_holds_the_signed_programs_beside_an_unchanged_manifest(self):
        self.prepare()
        self.launch.return_value = {'second_launch': {}}
        self.assertEqual(self.release('--portable-kit'), 0)
        dist = self.home / 'dist'
        kit = dist / self.KIT
        self.assertEqual((dist / (self.KIT + '.sha256')).read_text(), f'{sha(kit.read_bytes())}  {self.KIT}\n')
        with zipfile.ZipFile(kit) as archive:
            self.assertEqual({name.split('/')[1] for name in archive.namelist()}, {*build_portable.MEMBERS, *COMPONENT})
            for name, data in self.apps.items():
                self.assertEqual(archive.read(f'{windows.BASE}-portable/{name}'), windows.response(data))
        manifest = dist / (windows.BASE + '.manifest.json')
        self.assertNotIn(self.KIT, manifest.read_text())
        self.assertEqual({item['name'] for item in json.loads(manifest.read_text())['artifacts']}, {
            *self.apps, windows.SETUP, windows.BASE + '-portable.zip'})
        self.assertEqual(verify_release.main([str(manifest), '--platform', 'win32',
                                              '--require-windows-publisher', windows.PIN]), 0)

    def test_kit_is_optional_and_never_replaces_one(self):
        self.prepare()
        self.assertEqual(self.release(), 0)
        self.assertFalse((self.home / 'dist' / self.KIT).exists())
        for name in (self.KIT, self.KIT + '.sha256'):
            folder = self.home / name.replace('.', '-')
            folder.mkdir()
            (folder / name).write_bytes(b'earlier kit')
            self.launch.reset_mock()
            self.assertEqual(self.release('--portable-kit', folder=folder.name), 3)
            self.launch.assert_not_called()
            self.assertEqual([path.name for path in folder.iterdir()], [name])

    def test_unlaunched_or_unsigned_input_cannot_become_a_kit(self):
        for args in (['--portable-kit', '--no-verify'],
                     ['--portable-kit', '--installer', '--signpath-setup', str(self.home)]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                windows.build.main(['--dist', str(self.home / 'other'), *args])
            self.assertEqual(error.exception.code, 2)
        self.prepare()
        with patch.object(build_portable, 'build_kit', side_effect=build_portable.PortableError('fixture')):
            self.assertEqual(self.release('--portable-kit'), 2)


def elf(machine, payload=b''):
    return b'\x7fELF\x02\x01\x01\0AI\x02' + bytes(7) + machine.to_bytes(2, 'little') + bytes(44) + payload


class Opener:
    def __init__(self, *answers):
        self.answers, self.urls = list(answers), []

    def open(self, url, timeout):
        self.urls.append(url)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)


class AppImageRelease(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.runtime, self.dated = elf(183, b'runtime'), elf(183, b'dated runtime')
        self.enterContext(patch.dict(appimage.RUNTIMES, {
            release: dict(aarch64=sha(data)) for release, data in (('continuous', self.runtime), ('20251108', self.dated))}))
        self.wait = self.enterContext(patch.object(appimage.time, 'sleep'))
        self.name = f'proxy-workbench-{PRODUCT_VERSION}-linux-arm64.AppImage'

    def fetch(self, *answers):
        self.wait.reset_mock()
        opener = Opener(*answers)
        with redirect_stderr(io.StringIO()) as self.log:
            path = appimage.fetch_runtime('aarch64', self.home, opener=opener)
        base = 'https://github.com/AppImage/type2-runtime/releases/download/'
        self.assertTrue(all(url.startswith(base) and url.endswith('/runtime-aarch64') for url in opener.urls))
        return path.read_bytes(), [url.removeprefix(base).partition('/')[0] for url in opener.urls]

    def test_runtime_is_retried_and_a_replaced_file_does_not_stop_the_release(self):
        self.assertEqual(self.fetch(TimeoutError(), ConnectionResetError(), self.runtime),
                         (self.runtime, ['continuous'] * 3))
        self.assertEqual(self.wait.call_count, 2)
        self.assertEqual(self.log.getvalue(), '')
        # The project replaced its continuous build, as it does with every change.
        self.assertEqual(self.fetch(self.runtime + b'x', self.dated), (self.dated, ['continuous', '20251108']))
        self.assertIn('continuous: differs from its pin', self.log.getvalue())
        self.assertEqual(self.fetch(*[OSError()] * appimage.ATTEMPTS, self.dated),
                         (self.dated, ['continuous'] * appimage.ATTEMPTS + ['20251108']))

    def test_other_runtime_bytes_are_never_saved(self):
        for answers in ((self.runtime + b'x', self.dated + b'x'), (self.dated, self.runtime),
                        (OSError(),) * appimage.ATTEMPTS * 2):
            with self.assertRaisesRegex(appimage.ReleaseError, 'No reviewed AppImage runtime'):
                self.fetch(*answers)
        with self.assertRaisesRegex(appimage.ReleaseError, 'HTTPS'):  # never tries the next one after that
            self.fetch(appimage.ReleaseError('redirected away from HTTPS'))
        self.assertEqual(list(self.home.iterdir()), [])

    def test_redirects_must_stay_on_https(self):
        handler = appimage._OnlyHttps()
        request = urllib.request.Request('https://github.com/runtime')
        follow = handler.redirect_request(request, None, 302, 'Found', {}, 'https://release-assets.githubusercontent.com/a')
        self.assertEqual(follow.host, 'release-assets.githubusercontent.com')
        with self.assertRaisesRegex(appimage.ReleaseError, 'HTTPS'):
            handler.redirect_request(request, None, 302, 'Found', {}, 'http://release-assets.githubusercontent.com/a')

    def fake_build(self, *, publishers=None, launch=None, probe=(0, f'Proxy Workbench {PRODUCT_VERSION}\n'),
                   runtime=None):
        """Replace the freezer and both launches. Everything that names files is real."""
        events = []

        def image(target, runtime, digest, *, publishers=None):
            events.append('build')
            self.assertEqual(sha(runtime.read_bytes()), digest)
            target.write_bytes(elf(183, b'image'))
            target.chmod(0o700)
            self.publishers = publishers
            return dict(format='AppImage type 2', arch='aarch64', sha256=sha(target.read_bytes()), executed=False)

        def program(command, **options):
            events.append(tuple(command[1:]))
            self.assertEqual(options['env']['APPIMAGE_EXTRACT_AND_RUN'], '1')
            self.assertNotEqual(Path(command[0]).parent, Path(options['env']['HOME']).parent)
            return subprocess.CompletedProcess(command, probe[0], stdout=probe[1], stderr='')

        with (patch.object(appimage, 'machine', return_value='aarch64'),
              patch.object(build_linux_appimage, 'build_image', side_effect=image),
              patch.object(ci_appimage, 'verify', side_effect=launch or (lambda *_: events.append('launch'))),
              patch.object(appimage.urllib.request, 'build_opener', return_value=Opener(self.runtime)),
              patch.object(appimage.os, 'confstr', return_value='glibc 2.35', create=True),
              patch.object(appimage.subprocess, 'run', side_effect=program)):
            return appimage.build(self.home / 'dist', publishers=publishers, runtime=runtime), events

    @unittest.skipUnless(os.name == 'posix', 'the AppImage is built on Linux')
    def test_file_gets_its_release_name_only_after_both_launches(self):
        receipt, events = self.fake_build()
        self.assertEqual(events, ['build', 'launch', ('--version',)])
        image = self.home / 'dist' / self.name
        self.assertEqual({path.name for path in image.parent.iterdir()}, {self.name, self.name + '.sha256'})
        self.assertEqual(image.with_name(self.name + '.sha256').read_bytes(),
                         f'{sha(image.read_bytes())}  {self.name}\n'.encode())
        self.assertEqual(image.stat().st_mode & 0o777, 0o755)
        self.assertEqual(image.stat().st_nlink, 1)
        self.assertEqual((receipt['name'], receipt['requires'], receipt['executed'], receipt['publishers']),
                         (self.name, 'glibc 2.35', True, None))
        with self.assertRaisesRegex(appimage.ReleaseError, 'already exists'):
            self.fake_build()

    @unittest.skipUnless(os.name == 'posix', 'the AppImage is built on Linux')
    def test_a_local_runtime_must_be_one_of_the_reviewed_builds(self):
        local = self.home / 'runtime'
        local.write_bytes(self.dated + b'x')
        with self.assertRaisesRegex(appimage.ReleaseError, 'not one of the reviewed'):
            self.fake_build(runtime=local)
        self.assertEqual(list((self.home / 'dist').iterdir()), [])
        local.write_bytes(self.dated)  # fake_build compares the digest that the builder receives
        self.assertEqual(self.fake_build(runtime=local)[1][:2], ['build', 'launch'])

    @unittest.skipUnless(os.name == 'posix', 'the AppImage is built on Linux')
    def test_public_keys_are_required_in_the_packed_program(self):
        publishers = (b'a' * 32, b'd' * 32)
        receipt, events = self.fake_build(publishers=publishers)
        self.assertEqual(self.publishers, publishers)
        self.assertEqual(events[-1], ('asset-catalog', 'publishers', '--expect-assets', sha(b'a' * 32),
                                      '--expect-desktop', sha(b'd' * 32)))
        self.assertEqual(receipt['publishers'], dict(assets=sha(b'a' * 32), desktop=sha(b'd' * 32)))
        with self.assertRaisesRegex(ValueError, 'separate Desktop public key'):
            self.fake_build(publishers=(b'a' * 32, b'a' * 32))

    @unittest.skipUnless(os.name == 'posix', 'the AppImage is built on Linux')
    def test_failed_checks_leave_nothing_to_publish(self):
        def changes(image, receipt, work):
            image.write_bytes(b'other')

        for options, message in ((dict(launch=RuntimeError('no page')), 'no page'),
                                 (dict(launch=changes), 'changed while'),
                                 (dict(probe=(0, 'Proxy Workbench 0.0.1')), 'does not report version'),
                                 (dict(probe=(1, '')), 'does not report version')):
            with self.subTest(message), self.assertRaisesRegex((RuntimeError, appimage.ReleaseError), message):
                self.fake_build(**options)
            self.assertEqual(list((self.home / 'dist').iterdir()), [])

    @unittest.skipUnless(os.name == 'posix', 'the AppImage is built on Linux')
    def test_image_and_checksum_appear_together_or_not_at_all(self):
        image, target = self.home / 'built', self.home / self.name
        checksum = self.home / (self.name + '.sha256')
        image.write_bytes(b'new')
        for existing in (target, checksum):  # created by somebody else during the build
            existing.write_bytes(b'earlier')
            with self.assertRaises(appimage.ReleaseError):
                appimage.write_pair(image, sha(b'new'), target)
            self.assertEqual({path.name for path in self.home.iterdir()}, {'built', existing.name})
            self.assertEqual(existing.read_bytes(), b'earlier')
            existing.unlink()

    def pair(self):
        for arch, machine in (('x86_64', 62), ('arm64', 183)):
            name = f'proxy-workbench-{PRODUCT_VERSION}-linux-{arch}.AppImage'
            data = elf(machine, arch.encode())
            (self.home / name).write_bytes(data)
            (self.home / (name + '.sha256')).write_bytes(f'{sha(data)}  {name}\n'.encode())

    def verify(self):
        with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as error:
            code = appimage.main(['--verify', str(self.home)])
        return code, output.getvalue(), error.getvalue()

    def test_pair_is_checked_for_names_architectures_and_sums(self):
        self.pair()
        code, output, _ = self.verify()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output), {path.name: sha(path.read_bytes()) for path in self.home.glob('*.AppImage')})
        arm = self.home / self.name
        intel = self.home / self.name.replace('arm64', 'x86_64')
        for damage in (lambda: arm.write_bytes(arm.read_bytes() + b'x'), lambda: arm.write_bytes(intel.read_bytes()),
                       arm.unlink, (self.home / 'extra').touch, arm.with_name(arm.name + '.sha256').unlink,
                       lambda: arm.write_bytes(arm.read_bytes().replace(b'AI\x02', b'AI\x01'))):
            self.pair()
            (self.home / 'extra').unlink(missing_ok=True)
            self.assertEqual(self.verify()[0], 0)
            damage()
            code, output, error = self.verify()
            self.assertEqual((code, output), (2, ''))
            self.assertIn('AppImage release failed', error)

    def test_other_machines_are_told_where_to_build(self):
        for system, machine in (('darwin', 'arm64'), ('linux', 'armv7l')):
            with (patch.object(appimage.sys, 'platform', system),
                  patch.object(appimage.platform, 'machine', return_value=machine),
                  self.assertRaisesRegex(appimage.ReleaseError, 'x86_64 or arm64 Linux')):
                appimage.build(self.home / 'dist')
        self.assertFalse((self.home / 'dist').exists())


if __name__ == '__main__':
    unittest.main()
