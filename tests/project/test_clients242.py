"""Offline contract tests. Only packaging/ci_clients.py runs the installed clients."""
from contextlib import redirect_stderr
import hashlib
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from tests.project.test_ci_gate148 import JOBS, NEEDS

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import ci_clients as ci


class ClientMatrixTests(unittest.TestCase):
    def test_required_job_fetches_pinned_archives_then_runs_the_isolated_cli(self):
        self.assertIn('client-matrix', NEEDS)
        job = JOBS['client-matrix']
        self.assertIn('runs-on: ubuntu-latest', job)
        self.assertIn('persist-credentials: false', job)
        for forbidden in ('secrets.', 'continue-on-error', 'token:', 'upload-artifact'):
            self.assertNotIn(forbidden, job)
        fetch, run = job.split('        id: clients\n')
        sudos = [line.strip() for line in fetch.splitlines() if 'sudo ' in line]
        self.assertEqual(sudos, ['run: sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0'])
        self.assertNotIn('sudo ', run)
        core = next(iter(ci.dist._pins('linux-amd64').values()))
        self.assertIn(f'https://github.com/MetaCubeX/mihomo/releases/download/{core.version}/{core.archive}', fetch)
        self.assertIn(f'https://github.com/SagerNet/sing-box/releases/download/v{ci.SING_VERSION}/'
                      f'sing-box-{ci.SING_VERSION}-linux-amd64.tar.gz', fetch)
        self.assertIn("always() && (steps.clients.outcome != 'success' || steps.client_exchange.outcome != 'success')", run)
        for required in ('env -i ', '/usr/bin/unshare --user --map-current-user --net --', '-IB packaging/ci_clients.py',
                         '--mihomo-archive', '--sing-box-archive', 'run: exit 1'):
            self.assertIn(required, run)
        self.assertNotIn('curl ', run)
        offline, exchange = run.split('        id: client_exchange\n')
        self.assertIn('/usr/bin/unshare --user --map-current-user --net --', offline)
        self.assertNotIn('/usr/bin/unshare', exchange)
        self.assertNotIn('--confirm-loopback', offline)
        self.assertIn('--confirm-loopback-only', exchange)
        self.assertIn("steps.client_exchange.outcome != 'success'", exchange)
        for flag in ('--sing-box-archive', '--mihomo-archive', 'env -i '):
            self.assertIn(flag, exchange)

    def test_the_selected_methods_exist(self):
        self.assertEqual([name.split('.')[-3] for name in ci.REQUIRED],
                         ['test_proof227', 'test_kit239', 'test_kit240', 'test_clientgate190', 'test_clientconfig190'])
        self.assertEqual(len(set(ci.REQUIRED + ci.LOOPBACK_REQUIRED)), 6)
        loader = unittest.TestLoader()
        for name in ci.REQUIRED + ci.LOOPBACK_REQUIRED:
            test, = loader.loadTestsFromName(name)
            self.assertEqual(test.id(), name)
        self.assertFalse(loader.errors)

    def test_only_all_distinct_successes_pass(self):
        class Fixture(unittest.TestCase):
            def test_a(self):
                pass

            test_b = test_a
            test_c = test_a

            def test_skip(self):
                self.skipTest('unavailable')

            @unittest.expectedFailure
            def test_expected(self):
                self.fail()

            def test_failure(self):
                self.fail()

        def suite(*names):
            return unittest.TestSuite(Fixture('test_' + name) for name in names)

        good = suite('a', 'b', 'c')
        ids = tuple(test.id() for test in good)
        with redirect_stderr(io.StringIO()), patch.object(ci, 'REQUIRED', ids):
            ci.require_checks(good)
            for cases in ((), ('a', 'b'), ('a', 'b', 'b'), ('a', 'b', 'skip'),
                          ('a', 'b', 'expected'), ('a', 'b', 'failure')):
                with self.subTest(cases=cases), self.assertRaises(SystemExit):
                    ci.require_checks(suite(*cases))

    def test_archive_and_executable_are_both_verified_before_execution(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        target = 'linux-arm64'
        archive = home / 'client.tar.gz'
        data = b'synthetic executable'
        member = tarfile.TarInfo(f'sing-box-{ci.SING_VERSION}-{target}/sing-box')
        member.size = len(data)
        with tarfile.open(archive, 'w:gz') as package:
            package.addfile(member, io.BytesIO(data))
            package.addfile(tarfile.TarInfo('unused'))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        binary = hashlib.sha256(data).hexdigest()

        def stage(outer, inner, directory):
            pin = ci.SingPin(archive.stat().st_size, outer, len(data), inner)
            with patch.dict(ci.SING, {target: pin}):
                return ci.stage_sing(archive, target, directory)

        with patch.object(tarfile, 'open', side_effect=AssertionError('unverified archive')):
            with self.assertRaisesRegex(ValueError, 'archive_mismatch'):
                stage('0' * 64, binary, home)
        with self.assertRaisesRegex(ValueError, 'binary SHA-256 mismatch'):
            stage(digest, '0' * 64, home)
        destination = home / 'verified'
        destination.mkdir()
        self.assertEqual(stage(digest, binary, destination).read_bytes(), data)
        self.assertFalse((destination / 'unused').exists())
