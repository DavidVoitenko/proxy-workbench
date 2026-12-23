"""Run the required installed-server and client CLI checks from two offline archives."""
from __future__ import annotations

import argparse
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

from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.clients.sing_box_pins import SING, SING_VERSION, VALIDATOR_TARGETS, SingPin as SingPin


REQUIRED = (
    'tests.vpn.devices.test_proof227.InstalledMatrixTests.test_installed_server_two_installed_clients_and_reissue',
    'tests.vpn.devices.test_kit239.LocalClients.test_cli_preserves_extra_protocol_only_for_the_client_accepting_it',
    'tests.vpn.devices.test_kit240.InstalledReissue.test_pinned_clients_recheck_each_changed_profile_at_publication',
    'tests.vpn.devices.test_clientgate190.SubscriptionGate.test_native_client_checks_the_exact_generated_file_before_ssh',
    'tests.vpn.test_clientconfig190.MihomoHost.test_installed_mihomo_validates_exact_bytes_offline_before_ssh',
)
LOOPBACK_REQUIRED = (
    'tests.vpn.devices.test_clients155.InstalledBatch.test_exchanges_before_and_after_policy_update',
)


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
    if target not in VALIDATOR_TARGETS:
        parser.error('requires macOS or Linux on arm64 or amd64')
    mihomo = next(iter(dist._pins(target).values()))
    archive = args.mihomo_archive.absolute()
    # Each CLI fixture installs this archive again, verifying the executable as well.
    dist._local_archive(archive, mihomo).close()
    with tempfile.TemporaryDirectory(prefix='pwb-matrix-') as folder:
        home = Path(folder).resolve()
        binary = stage_sing(args.sing_box_archive.absolute(), target, home)
        env = dict(HOME=str(home), TMPDIR=str(home), PROXY_WORKBENCH_DATA=str(home / 'data'),
                   PATH='/usr/bin:/bin', PYTHONUTF8='1',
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
