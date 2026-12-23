"""Opt-in real gh integration. See docs/development/signing.md for the public inputs."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.delivery import release_provenance as origin


FIXTURE = os.getenv('PWB_TEST_GH_ATTESTATION_DIR')
SCRIPT = Path(__file__).resolve().parents[2] / 'packaging/verify_release_offline.py'
TAG = 'v1.1.11'
COMMIT = '2ed192cd39d8a5173b6ef7c4beaa746a2d3bf1aa'
CONTROL = dict(repository='github/gh-ost', workflow='github/gh-ost/.github/workflows/release.yml',
               commit=COMMIT, tag=TAG)


def sha(data):
    return hashlib.sha256(data).hexdigest()


@unittest.skipUnless(FIXTURE, 'Set PWB_TEST_GH_ATTESTATION_DIR for the offline GitHub CLI control')
class GitHubAttestationTests(unittest.TestCase):
    def setUp(self):
        source = Path(FIXTURE).absolute()
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.artifact = source / 'SHA256SUMS'
        self.root = source / 'trusted_root.jsonl'
        self.assertEqual(sha(self.artifact.read_bytes()),
                         '341b1228f57c2024c3766c9ca219f0d4f2d63f01c293a85f83797ddbae206365')
        raw = (source / 'tagged.json').read_bytes()
        self.assertEqual(sha(raw), 'a431ef9fa4f96f322fc6e834b45d6d60b3bf244598ac823dfb5db4dbd5362e4f')
        # GitHub's download page serves indented JSON. gh attestation download
        # and the release proof use one intact Sigstore bundle per line.
        self.bundle = self.tmp / 'attestation.jsonl'
        self.bundle.write_bytes(json.dumps(json.loads(raw), separators=(',', ':')).encode() + b'\n')

    def test_signed_checksums_and_negative_controls(self):
        origin.verify_tagged_bundle(self.artifact, self.bundle, self.root, **CONTROL)
        changed = self.tmp / self.artifact.name
        changed.write_bytes(self.artifact.read_bytes() + b' ')
        for label, artifact, overrides in [
            ('modified bytes', changed, {}),
            ('different owner', self.artifact, dict(repository='unrelated/gh-ost')),
            ('workflow', self.artifact, dict(workflow='github/gh-ost/.github/workflows/other.yml')),
            ('commit', self.artifact, dict(commit='0' * 40)),
            ('tag', self.artifact, dict(tag='v1.1.12')),
            ('project policy', self.artifact, dict(repository=origin.REPOSITORY, workflow=origin.WORKFLOW)),
        ]:
            with self.subTest(label=label):
                with self.assertRaises(origin.VerificationError) as err:
                    origin.verify_tagged_bundle(artifact, self.bundle, self.root, **(CONTROL | overrides))
                self.assertEqual(err.exception.code, 'attestation')

    def test_offline_cli_rejects_repackaged_foreign_proof(self):
        # Even with a consistent local inventory and pin, a different
        # project's valid evidence cannot authenticate Proxy Workbench.
        folder = self.tmp / 'downloads'
        folder.mkdir()
        digests = {}
        for name in origin.asset_names(TAG):
            (folder / name).write_bytes(name.encode())
            digests[name] = sha(name.encode())
        index = origin.checksum_bytes(digests)
        (folder / origin.INDEX).write_bytes(index)
        digests[origin.INDEX] = sha(index)
        proof = self.tmp / 'proof.json'
        proof.write_bytes(json.dumps(dict(
            format='release-attestations-v1', tag=TAG, commit=COMMIT, digests=digests,
            root=self.root.read_text(encoding='utf-8'),
            bundles=dict.fromkeys(digests, self.bundle.read_text(encoding='utf-8')),
        )).encode())
        result = subprocess.run(
            [sys.executable, str(SCRIPT), 'check', TAG, str(folder), '--commit', COMMIT,
             '--proof', str(proof), '--proof-sha256', sha(proof.read_bytes())],
            capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(origin.INDEX.encode(), result.stderr)
        self.assertFalse(result.stdout)
