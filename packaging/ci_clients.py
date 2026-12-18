"""Run the required installed-server and client CLI checks from two offline archives."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from proxy_workbench import vpn_distribution as dist


REQUIRED = (
    'tests.test_proof227.InstalledMatrixTests.test_installed_server_two_installed_clients_and_reissue',
    'tests.test_kit239.LocalClients.test_cli_preserves_extra_protocol_only_for_the_client_accepting_it',
    'tests.test_kit240.InstalledReissue.test_pinned_clients_recheck_each_changed_profile_at_publication',
)
LOOPBACK_REQUIRED = (
    'tests.test_clients155.InstalledBatch.test_exchanges_before_and_after_policy_update',
)
SING_VERSION = '1.14.9'


@dataclass(frozen=True)
class SingPin:
    archive_size: int
    archive_sha256: str
    size: int
    sha256: str


SING = {
    'darwin-arm64': SingPin(
        29489461, 'eabde74438348b7e4566515eb76a7b575578fd38578189ecbd98586e50c462b5',
        84731266, '6024a94629970495a6ccbb610b30ea5a68a0f6bf491143ae4003a2f2ab384c97'),
    'linux-arm64': SingPin(
        29467651, '4b5430e10694163a03abe0781213a4e1d9120394c21b65edcd6337d1b3a0d505',
        76480741, '6c197cce43fd8c7aeeb409576d5a507a1a943b17ef586abac07ba321237e4dec'),
}


def stage_sing(archive, target, home):
    pin = SING[target]
    # Verify the exact bytes opened by tarfile. Never unpack paths or links from the archive.
    with dist._local_archive(archive, pin) as verified, tarfile.open(fileobj=verified, mode='r:gz') as package:
        member = package.getmember(f'sing-box-{SING_VERSION}-{target}/sing-box')
        if not member.isfile() or member.size != pin.size:
            raise ValueError('invalid sing-box member')
        binary = home / 'sing-box'
        with package.extractfile(member) as source, binary.open('xb') as output:
            dist._verify(source, pin.size, pin.sha256, 'sing-box binary SHA-256 mismatch', output)
        binary.chmod(0o500)
        return binary


class MatrixResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test.id())


def require_checks(suite, required=None):
    if required is None:
        required = REQUIRED
    result = unittest.TextTestRunner(verbosity=2, resultclass=MatrixResult).run(suite)
    if (not result.wasSuccessful() or result.skipped or result.expectedFailures
            or result.testsRun != len(required) or sorted(result.passed) != sorted(required)):
        raise SystemExit('Required client CLI checks did not all pass')


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--mihomo-archive', type=Path, required=True)
    parser.add_argument('--sing-box-archive', type=Path, required=True)
    local = parser.add_mutually_exclusive_group()
    local.add_argument('--confirm-loopback-check', action='store_true',
                       help='also start isolated local pairs and require exchanges before and after a batch update')
    local.add_argument('--confirm-loopback-only', action='store_true',
                       help='run the local exchanges separately after the sandboxed offline checks')
    args = parser.parse_args()
    target = dist._target()
    if target not in SING:
        parser.error('requires native macOS or Linux ARM64')
    mihomo = next(iter(dist._pins(target).values()))
    archive = args.mihomo_archive.absolute()
    # Each CLI fixture installs this archive again, verifying the executable as well.
    dist._local_archive(archive, mihomo).close()
    with tempfile.TemporaryDirectory(prefix='pwb-matrix-') as folder:
        home = Path(folder).resolve()
        binary = stage_sing(args.sing_box_archive.absolute(), target, home)
        env = dict(HOME=str(home), TMPDIR=str(home), PATH='/usr/bin:/bin', PYTHONUTF8='1',
                   PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1',
                   PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring', PROXY_WORKBENCH_SYSTEM_PROXY='0',
                   PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE=str(archive),
                   PROXY_WORKBENCH_TEST_SING_BOX=str(binary),
                   PROXY_WORKBENCH_TEST_SING_BOX_VERSION=SING_VERSION,
                   PROXY_WORKBENCH_TEST_SING_BOX_SHA256=SING[target].sha256)
        # The decorators read the pins at import time. CLI children start in the checkout.
        with patch.dict(os.environ, env, clear=True), patch.object(tempfile, 'tempdir', str(home)):
            os.chdir(ROOT)
            required = LOOPBACK_REQUIRED if args.confirm_loopback_only else REQUIRED
            if args.confirm_loopback_check:
                required += LOOPBACK_REQUIRED
            require_checks(unittest.defaultTestLoader.loadTestsFromNames(required), required)
    suffix = ' (offline and loopback)' if args.confirm_loopback_check else (
        ' (loopback only)' if args.confirm_loopback_only else '')
    print(f'Passed on {target}: Mihomo {mihomo.version} server × '
          f'Mihomo {mihomo.version} and sing-box {SING_VERSION}{suffix}')


if __name__ == '__main__':
    main()
