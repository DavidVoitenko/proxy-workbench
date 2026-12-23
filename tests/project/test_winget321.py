"""Exercise WinGet upgrade checks on private checkouts and synthetic review bundles."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

from tests.native import test_packaging205 as transfer
from tests.project import test_release228 as recovery
from tests.native import test_winget169 as staged

# Fixtures add packaging/ to sys.path.
# isort: split
import package_managers as pm
import package_managers_catalog as catalog
import package_managers_winget as winget

PREVIOUS = '3.0.10'


def baseline(checkout, package_id, *, app_id=None, signed=False, digest=None):
    """Produce the old three-file catalog and its independent, placeholder-ID Actions review."""
    review = checkout.parent / 'old-review'
    setup = dict(name=f'{pm.PRODUCT}-{PREVIOUS}-windows-x64-setup.exe', sha256=digest or catalog.sha(b'old setup'))
    project = pm.project_description('Previous description')
    code = app_id or pm.installer_facts()['app_id']
    inputs = (PREVIOUS, dict(setup=setup), project, dict(product_code=code + '_is1'))
    files = pm.render_winget(*inputs)
    files['scoop/proxy-workbench.json'] = '{}\n'
    target = dict(artifact=setup['name'], sha256=setup['sha256'], signed=signed, architecture='x64',
                  package_id=pm.DEFAULT_PACKAGE_ID, app_id=code, description=project['description'])
    release = dict(repository=winget.origin.REPOSITORY, workflow=winget.origin.WORKFLOW,
                   tag='v' + PREVIOUS, commit='a' * 40, index_sha256='b' * 64)
    _, pin = catalog.write_bundle(review, files, dict(version=PREVIOUS, release=release, targets=dict(winget=target)))
    publisher, name = package_id.split('.')
    folder = checkout / 'manifests' / publisher[0].lower() / publisher / name / PREVIOUS
    folder.mkdir(parents=True)
    for path, text in pm.render_winget(*inputs, package_id=package_id).items():
        (folder / Path(path).name).write_bytes(text.encode())
    return folder, ['--previous-review', review, '--previous-report-sha256', pin]


class PrivateCheckoutTests(unittest.TestCase):
    def setUp(self):
        self.fx = staged.WinGetTests()
        self.addCleanup(lambda: self.assertTrue(self.fx.doCleanups()))
        self.fx.setUp()
        self.checkout = self.fx.out.parent / 'private checkout'
        self.checkout.mkdir()
        self.args = []
        for name, value in self.fx.options.items():
            self.args.extend(['--' + name.replace('_', '-'), value])

    def cli(self, *args, fail=None, check=False):
        command = [sys.executable, '-B', winget.__file__, *self.args, '--checkout', self.checkout,
                   '--check' if check else '--out', self.fx.out, *args]
        with subprocess.Popen(list(map(str, command)), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True) as process:
            out, err = process.communicate(timeout=30)
        self.assertEqual(process.returncode, int(bool(fail)), err)
        if fail:
            self.assertIn(fail, err)
            self.assertFalse(out)
            return
        return json.loads(out)

    def test_candidate_id_before_and_after_manual_handoff(self):
        old, flags = baseline(self.checkout, staged.ID)
        (old.parent / '3.0.9').mkdir()
        before = transfer.contents(self.checkout)
        result = self.cli(*flags)
        self.assertEqual(result['winget_upgrade']['previous_version'], PREVIOUS)
        self.assertEqual(result['winget_upgrade']['package_id'], staged.ID)
        self.assertEqual(result['winget_upgrade']['product_code'], pm.installer_facts()['product_code'])
        self.assertEqual(result, self.cli(*flags, check=True))
        self.assertEqual(before, transfer.contents(self.checkout))
        self.assertNotIn('winget_upgrade', json.loads((self.fx.out / catalog.REPORT).read_bytes()))
        current = self.checkout / result['manifest_dir']
        shutil.copytree(self.fx.out / result['manifest_dir'], current)
        self.cli(*flags, check=True, fail='non-older')
        self.assertTrue(self.cli(*flags, '--check-applied', check=True)['checkout_verified'])
        path = next(current.glob('*.installer.yaml'))
        path.write_bytes(path.read_bytes().replace(b'user', b'machine'))
        self.cli(*flags, '--check-applied', check=True, fail='differs')

    def test_pin_latest_version_and_original_checkout_are_required(self):
        old, flags = baseline(self.checkout, staged.ID)
        self.cli(fail='--previous-review')
        self.cli(*flags[:2], fail='together')
        self.cli(*flags[:-1], '0' * 64, fail='Actions log')
        self.cli(*flags, '--check-applied', fail='requires --check')
        (old.parent / '3.0.11').mkdir()
        self.cli(*flags, fail='Latest WinGet version 3.0.11')
        (old.parent / '3.0.11').rmdir()
        path = next(old.glob('*.installer.yaml'))
        raw = path.read_bytes()
        for original, replacement in [(b'x64', b'arm64'), (b'user', b'machine'), (b'inno', b'exe')]:
            path.write_bytes(raw.replace(original, replacement))
            self.cli(*flags, fail='differs')
        path.unlink()
        path.symlink_to(next(flags[1].rglob('*.installer.yaml')))
        self.cli(*flags, fail='link')
        self.assertFalse(self.fx.out.exists())

    def test_different_product_code_lost_signature_and_unchanged_installer(self):
        for kwargs, error in [
            (dict(app_id='{00000000-0000-0000-0000-000000000000}'), 'ProductCode'),
            (dict(signed=True), 'unsigned'),
            (dict(digest=catalog.sha((self.fx.dist / staged.SETUP).read_bytes())), 'reuses'),
        ]:
            with self.subTest(error=error):
                _, flags = baseline(self.checkout, staged.ID, **kwargs)
                self.cli(*flags, fail=error)
                self.assertFalse(self.fx.out.exists())
                shutil.rmtree(flags[1])
                shutil.rmtree(self.checkout / 'manifests')

    def test_empty_checkout_and_case_alias(self):
        (self.checkout / 'Manifests').mkdir()
        self.cli(fail='case conflict')
        (self.checkout / 'Manifests').rmdir()
        report = self.cli()
        self.assertIsNone(report['winget_upgrade'])
        self.cli('--checkout', self.fx.out, '--check-applied', check=True, fail='separate directories')
        shutil.copytree(self.fx.out / 'manifests', self.checkout / 'manifests')
        self.assertTrue(self.cli('--check-applied', check=True)['checkout_verified'])


class CheckedTransferTests(unittest.TestCase):
    def test_batch_and_recovery_bind_the_prior_review(self):
        case = recovery.RecoveryTests()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        old, flags = baseline(case.fx.winget, pm.DEFAULT_PACKAGE_ID)
        before = case.fx.snapshot()
        case.cli(*flags[:-1], '0' * 64, '--apply', failure='Actions log')
        self.assertEqual(before, case.fx.snapshot())
        plan = case.cli(*flags)
        self.assertEqual(plan['winget_upgrade']['previous_review_sha256'], flags[-1])
        case.cli(*flags, '--apply', interrupt='apply')
        case.cli('--recover', failure='Recovery record differs')
        self.assertTrue(case.cli(*flags, '--recover', '--apply')['recovered'])
        self.assertEqual(before, case.fx.snapshot())
        self.assertTrue(case.cli(*flags, '--apply')['applied'])
        self.assertTrue(case.cli(*flags, '--check-applied')['verified'])
        next(old.glob('*.yaml')).write_bytes(b'changed')
        case.cli(*flags, '--check-applied', failure='differs')
