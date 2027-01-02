"""Simulate the complete report-to-release handoff without a tag or any network."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import review_release_reports as vt

TAG = 'v3.2.0'
COMMIT = 'a' * 40
WORKFLOW = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
JOIN = 'python-package-and-desktop-release'


class ReleaseReview(unittest.TestCase):
    tag = TAG

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'staged'
        self.root.mkdir()
        self.output = self.home / 'outputs'
        self.enterContext(patch.dict(os.environ, {'GITHUB_OUTPUT': str(self.output),
                                                  'PWB_VT_API_KEY': 'fixture-only-not-a-secret'}, clear=True))
        self.gh = self.enterContext(patch.object(vt.origin, 'gh'))
        self.lookup = self.enterContext(patch.object(vt, '_lookup', side_effect=self.report))
        self.flagged = None
        self.sizes = {}
        self.groups = {}
        for group in vt._groups(self.tag):
            directory = self.root / ('reviewed-' + group)
            directory.mkdir()
            self.groups[group] = []
        for name in vt.origin.asset_names(self.tag):
            if name.startswith('proxy_workbench-'):
                group = 'python'
            elif '.tar.gz' in name:
                group = 'source'
            elif name.endswith(('.apk', '.apk.sha256')):
                group = 'android'
            elif '.AppImage' in name:
                group = 'linux'
            elif 'macos' in name:
                group = 'arm64' if 'arm64' in name else 'x86_64'
            else:
                group = 'windows'
            path = self.root / ('reviewed-' + group) / name
            data = ('fixture:' + name).encode()
            path.write_bytes(data)
            if name.endswith(('.exe', '.zip', '.dmg', '.tar.gz', '.whl', '.apk', '.AppImage')):
                self.sizes[hashlib.sha256(data).hexdigest()] = len(data)
                self.groups[group].append(path)
        (self.root / 'reviewed-source/notes.md').write_bytes(b'Release notes')

    def report(self, digest, key):
        stats = dict(malicious=0, suspicious=int(self.flagged == digest), harmless=1, undetected=0)
        attrs = dict(sha256=digest, size=self.sizes[digest], last_analysis_date=int(time.time()),
                     last_analysis_stats=stats)
        return json.dumps(dict(data=dict(type='file', id=digest, attributes=attrs))).encode()

    def cli(self, expected, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = vt.main(list(map(str, args)))
        self.assertNotIn('fixture-only', buf.getvalue())
        self.assertNotIn(str(self.home), buf.getvalue())
        self.assertEqual(code, expected, buf.getvalue())
        return json.loads(buf.getvalue())

    def stage(self, alert=None):
        for group, paths in self.groups.items():
            if alert == group:
                self.flagged = hashlib.sha256(paths[0].read_bytes()).hexdigest()
            self.cli(int(alert == group), '--lookup-hashes', '--release-group', group, *paths)
        for line in self.output.read_text(encoding='utf8').splitlines():
            group, fingerprint = line.split('=')
            self.assertRegex(fingerprint, '^[a-f0-9]{64}$')
            os.environ['REVIEWED_' + group.upper()] = fingerprint
        del os.environ['PWB_VT_API_KEY']

    def verify(self, expected):
        return self.cli(expected, '--verify-staged', '--tag', self.tag, '--commit', COMMIT, self.root)

    def test_all_reviews_then_attestations_without_published_release(self):
        self.stage()
        self.assertEqual(self.verify(0)['attachments'], 22)
        self.assertEqual(self.lookup.call_count, 10)
        self.assertEqual(self.gh.call_count, 22)
        for call in self.gh.call_args_list:
            self.assertEqual(call.args[:2], ('attestation', 'verify'))
            self.assertEqual(call.args[3:], ('--repo', vt.origin.REPOSITORY, '--signer-workflow',
                                             vt.origin.WORKFLOW, '--source-digest', COMMIT))

    def test_one_alert_blocks_every_attachment(self):
        self.stage(alert='x86_64')
        self.assertNotIn('REVIEWED_X86_64', os.environ)
        self.assertEqual(self.verify(2)['code'], 'review_mismatch')
        self.gh.assert_not_called()

    def test_changed_bytes_missing_and_extra_assets_never_pass(self):
        self.stage()
        package = self.groups['python'][0]
        package.write_bytes(b'changed')
        self.assertEqual(self.verify(2)['code'], 'review_mismatch')
        package.rename(package.with_suffix('.other'))
        self.assertEqual(self.verify(2)['code'], 'incomplete_staging')
        self.gh.assert_not_called()

    def test_legacy_release_rejects_android_staging(self):
        self.stage()
        (self.root / 'reviewed-android').mkdir()
        self.assertEqual(self.verify(2)['code'], 'incomplete_staging')
        self.gh.assert_not_called()

    def test_failed_attestation_is_fatal(self):
        self.stage()
        self.gh.side_effect = vt.origin.VerificationError('attestation')
        self.assertEqual(self.verify(2)['code'], 'staged_attestation_failed')

    def test_no_direct_release_on_review_path_and_publishers_wait(self):
        jobs = dict(re.findall(r'^  ([a-z-]+):\n(.*?)(?=^  [a-z-]+:\n|\Z)',
                               WORKFLOW.split('jobs:\n')[1], re.M | re.S))
        self.assertEqual(WORKFLOW.count('secrets.PWB_VT_API_KEY'), 6)
        self.assertEqual(WORKFLOW.count('softprops/action-gh-release@'), 8)
        for job in ('source-archive', 'python-package', 'windows-desktop', 'macos-desktop', 'linux-desktop', 'android-apk'):
            section = jobs[job]
            self.assertIn("if: vars.PWB_VT_REVIEW != 'enabled'\n        uses: softprops/", section)
            self.assertIn('steps.review.outputs.', section)
            self.assertLess(section.index('--release-group'), section.index('actions/upload-artifact@'))
            self.assertIn("if: vars.PWB_VT_REVIEW == 'enabled'\n        uses: actions/upload-artifact@", section)
        self.assertIn('runs-on: ubuntu-latest', jobs['android-apk'])
        source = jobs['source-archive']
        self.assertIn('android: ${{ steps.android.outputs.required }}', source)
        self.assertIn('rp.includes_android(os.environ["TAG"])', source)
        self.assertIn("runner.environment == 'github-hosted'", source)
        self.assertIn('github.triggering_actor == github.repository_owner', source)
        self.assertIn('native/android-vpn/release/release.py manifest "$TAG" "$tmp"', source)
        self.assertLess(source.index('release.py manifest'), source.index('repeat_build.py build source'))
        self.assertLess(source.index('release.py manifest'), source.index('softprops/'))
        self.assertLess(source.index('release.py manifest'), source.index('actions/attest@'))
        android_job = jobs['android-build']         # holds the keystore. Publishing is another job.
        self.assertIn("needs.source-archive.outputs.android == 'true'", android_job)
        self.assertIn("runner.environment == 'github-hosted'", android_job)
        self.assertIn('github.triggering_actor == github.repository_owner', android_job)
        self.assertIn('branding.PRODUCT_VERSION', android_job)
        gate = jobs[JOIN]
        self.assertIn('needs: [source-archive, python-package, windows-desktop, macos-desktop, linux-desktop, android-apk, defender]', gate)
        self.assertIn("needs.source-archive.outputs.android == 'true' && needs.android-apk.result == 'success'", gate)
        self.assertIn("needs.source-archive.outputs.android == 'false' && needs.android-apk.result == 'skipped'", gate)
        self.assertIn("${{ needs.source-archive.outputs.android == 'true' && 'staged/reviewed-android/*' || '' }}", gate)
        self.assertNotIn('continue-on-error', WORKFLOW)
        self.assertNotIn('PWB_VT_API_KEY', gate)
        self.assertIn('merge-multiple: false', gate)
        self.assertLess(gate.index('--verify-staged'), gate.index('softprops/'))
        for group in ('source', 'python', 'windows', 'arm64', 'x86_64', 'linux', 'android'):
            self.assertIn('REVIEWED_' + group.upper() + ':', gate)
            self.assertIn('staged/reviewed-' + group + '/', gate)
        for job in ('pypi-publish', 'container-image', 'release-checksums'):
            self.assertIn('needs: ' + JOIN + '\n', jobs[job])
        self.assertIn('packaging/release_checksums.py', jobs['release-checksums'])


class AndroidReleaseReview(unittest.TestCase):
    tag = 'v3.3.3'
    setUp = ReleaseReview.setUp
    report = ReleaseReview.report
    cli = ReleaseReview.cli
    stage = ReleaseReview.stage
    verify = ReleaseReview.verify

    def test_v333_reviews_and_attests_all_six_groups(self):
        self.assertIn('android', self.groups)
        self.assertEqual([p.name for p in self.groups['android']], ['workbench-vpn-3.3.3-android-arm64.apk'])
        self.stage()
        self.assertRegex(os.environ['REVIEWED_ANDROID'], '^[a-f0-9]{64}$')
        self.assertEqual(self.verify(0)['attachments'], 24)
        self.assertEqual(self.lookup.call_count, 11)
        self.assertEqual(self.gh.call_count, 24)
        for call in self.gh.call_args_list:
            self.assertEqual(call.args[:2], ('attestation', 'verify'))
            self.assertEqual(call.args[3:], ('--repo', vt.origin.REPOSITORY, '--signer-workflow',
                                             vt.origin.WORKFLOW, '--source-digest', COMMIT))

    def test_v333_android_alert_blocks_every_attachment(self):
        self.stage(alert='android')
        self.assertNotIn('REVIEWED_ANDROID', os.environ)
        self.assertEqual(self.verify(2)['code'], 'review_mismatch')
        self.gh.assert_not_called()

    def test_v333_changed_missing_apk_or_sidecar_never_pass(self):
        self.stage()
        apk = self.groups['android'][0]
        apk.write_bytes(b'tampered')
        self.assertEqual(self.verify(2)['code'], 'review_mismatch')
        sidecar = apk.with_name(apk.name + '.sha256')
        sidecar.unlink()
        self.assertEqual(self.verify(2)['code'], 'incomplete_staging')
        sidecar.write_bytes(b'restored')
        apk.unlink()
        self.assertEqual(self.verify(2)['code'], 'incomplete_staging')
        self.gh.assert_not_called()

    def test_v333_missing_android_group_is_rejected(self):
        self.stage()
        android_dir = self.root / 'reviewed-android'
        for child in android_dir.iterdir():
            child.unlink()
        android_dir.rmdir()
        self.assertEqual(self.verify(2)['code'], 'incomplete_staging')
        self.gh.assert_not_called()

    def test_v333_failed_android_attestation_is_fatal(self):
        self.stage()
        self.gh.side_effect = vt.origin.VerificationError('attestation')
        self.assertEqual(self.verify(2)['code'], 'staged_attestation_failed')


class LinuxReleaseReview(unittest.TestCase):
    tag = 'v3.3.4'
    setUp = ReleaseReview.setUp
    report = ReleaseReview.report
    cli = ReleaseReview.cli
    stage = ReleaseReview.stage
    verify = ReleaseReview.verify

    def test_v334_reviews_and_attests_the_kit_and_both_appimages(self):
        self.assertEqual(len(self.groups['linux']), 2)
        self.assertIn('proxy-workbench-3.3.4-windows-x64-portable-kit.zip', [p.name for p in self.groups['windows']])
        self.stage()
        self.assertEqual(self.verify(0)['attachments'], 30)
        self.assertEqual(self.lookup.call_count, 14)
        self.assertEqual(self.gh.call_count, 30)

    def test_v334_flagged_missing_or_changed_appimage_blocks_everything(self):
        self.stage(alert='linux')
        self.assertNotIn('REVIEWED_LINUX', os.environ)
        self.assertEqual(self.verify(2)['code'], 'review_mismatch')
        self.groups['linux'][0].unlink()
        self.assertEqual(self.verify(2)['code'], 'incomplete_staging')
        self.gh.assert_not_called()
