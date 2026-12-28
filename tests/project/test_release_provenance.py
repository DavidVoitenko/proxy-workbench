"""Verify the relationship between the build, attestation and publication steps offline."""
from pathlib import Path
import re
import unittest


WORKFLOWS = Path(__file__).resolve().parents[2] / '.github/workflows'
RELEASE = (WORKFLOWS / 'release.yml').read_text(encoding='utf8')


class ProvenanceTests(unittest.TestCase):
    def test_release_attests_the_exact_upload_lists_after_checksums(self):
        jobs = dict(re.findall(r'^  ([a-z-]+):\n(.*?)(?=^  [a-z-]+:\n|\Z)', RELEASE.split('jobs:\n', 1)[1],
                               re.M | re.S))
        for name in ('source-archive', 'python-package', 'windows-desktop', 'macos-desktop', 'android-apk'):
            with self.subTest(job=name):
                job = jobs[name]
                self.assertRegex(job, r'uses: actions/attest@[a-f0-9]{40}\b')
                self.assertLess(job.index('actions/attest@'), job.index('softprops/action-gh-release@'))
                subjects, files = [match.strip().splitlines() for match in
                                   re.findall(r'^(?: +)(?:subject-path|files): \|\n((?: {12}dist/.+\n?)+)', job, re.M)]
                self.assertEqual(subjects, files)
                self.assertTrue(any('sha256' in s or 'SHA256SUMS' in s for s in subjects))
        # No source upload or tag creation until all disjoint workers passed.
        tests = jobs['release-tests']
        self.assertIn('    needs: [release-tests, full-tests]\n', jobs['source-archive'])
        self.assertNotIn('    if:', jobs['source-archive'].split('    steps:', 1)[0])
        self.assertIn('shard: [0, 1, 2, 3, 4, 5]', tests)
        self.assertIn('run: python packaging/run_tests.py --shard-index ${{ matrix.shard }} '
                      '--shard-count 6 --workers 2', tests)
        self.assertIn('contents: read', tests)
        self.assertIn('persist-credentials: false', tests)
        self.assertNotIn('continue-on-error', tests)
        self.assertNotIn('secrets.', tests)
        # The complete macOS run is nightly.yml itself, so the two cannot differ.
        self.assertRegex(jobs['full-tests'], r'^ +name: .+\n +needs: main-has-workflows\n +uses: \./\.github/workflows/nightly\.yml\n'
                                             r' +with:\n +macos-tested: \$\{\{ vars\.PWB_MACOS_TESTED \}\}\n'
                                             r' +skip-arm64: true\n'
                                             r' +permissions:\n +contents: read\n$')
        nightly = (WORKFLOWS / 'nightly.yml').read_text(encoding='utf-8')
        self.assertIn('\n  workflow_call:\n', nightly)
        self.assertEqual(set(re.findall(r'os: macos-15-intel, python-version: "([\d.]+)"', nightly)),
                         {'3.11', '3.12', '3.14'})

    def test_unsigned_release_still_requires_all_packages_and_attested_checksums(self):
        join = RELEASE.split('\n  python-package-and-desktop-release:\n', 1)[1].split('\n  release-checksums:', 1)[0]
        self.assertIn('!cancelled()', join)
        for job in ('source-archive', 'python-package', 'windows-desktop', 'macos-desktop', 'android-apk'):
            self.assertIn(f"needs.{job}.result == 'success'", join)
        verify = join.split('      - name: Confirm the published tag', 1)[1]
        self.assertNotIn('if:', verify)
        self.assertIn('test "$actual" = "$GITHUB_SHA"', verify)
        for job, parent in [('release-checksums', 'python-package-and-desktop-release'),
                            ('container-image', 'python-package-and-desktop-release'),
                            ('container-index', 'container-image')]:
            block = RELEASE.split(f'\n  {job}:\n', 1)[1].split('    steps:', 1)[0]
            self.assertIn(f"needs: {parent}", block)
            self.assertIn(f"!cancelled() && needs.{parent}.result == 'success'", block)

    def test_container_promotes_a_checked_immutable_digest(self):
        job = RELEASE.split('\n  container-index:\n', 1)[1]
        self.assertIn('subject-digest: $' + '{{ steps.index.outputs.digest }}', job)
        self.assertIn('id-token: write', job)
        self.assertIn('attestations: write', job)
        self.assertLess(job.index('verify_platforms "$build"'), job.index('actions/attest@'))
        self.assertLess(job.index('actions/attest@'), job.index('--tag "$IMAGE:latest"'))
        self.assertIn('"$IMAGE@$DIGEST"', job)
        self.assertIn('test "sha256:$actual" = "$DIGEST"', job)

    def test_pypi_is_opt_in_for_owner_tags_and_reuses_the_verified_wheel(self):
        publisher = RELEASE.split('\n  pypi-publish:\n', 1)[1].split('\n  windows-desktop:', 1)[0]
        for condition in ("github.event_name == 'push'", "startsWith(github.ref, 'refs/tags/v')",
                          "vars.PUBLISH_PYPI == 'true'", 'github.actor == github.repository_owner',
                          'needs: python-package', 'environment: pypi', 'id-token: write'):
            self.assertIn(condition, publisher)
        self.assertEqual(RELEASE.count('name: verified-python-wheel'), 2)
        self.assertNotIn('actions/checkout', publisher)
        self.assertNotIn('secrets.', publisher)
        self.assertNotIn('contents: write', publisher)
        self.assertLess(publisher.index('gh attestation verify'), publisher.index('pypa/gh-action-pypi-publish@'))
        self.assertIn('--source-digest "$GITHUB_SHA"', publisher)
