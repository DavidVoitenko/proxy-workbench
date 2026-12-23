"""Detached signatures over temporary deliveries. All signing keys are ephemeral."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery import delivery_signature as cli, offline_delivery as delivery, offline_kit as kit
from proxy_workbench.base import module_tree
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.base.paths import PACKAGE
from tests.support.offline_guard import offline_network
from tests.delivery.test_offline_delivery import make_zip
from tests.delivery.test_offline_kit import VERSION, add_compatible, body, pack, sha


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class DeliverySignatureTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE '))).resolve()
        self.delivery = self.base / 'offline folder'
        self.sidecar = self.base / 'delivery.sig'
        self.public = self.base / 'trusted.pub'
        self.key = Ed25519PrivateKey.generate()
        self.seed = self.key.private_bytes_raw().hex()
        self.public_hex = self.key.public_key().public_bytes_raw().hex()
        self.public.write_text(self.public_hex + '\n')
        self.app = self.base / 'Workbench.zip'
        self.app.write_bytes(make_zip())
        self.digest = sha(self.app.read_bytes())
        self.cores, targets = [], {}
        for target in kit.PLATFORMS:
            binary, raw = body(target), pack(target)
            member = f'mihomo-{target}.exe' if target.startswith('windows-') else None
            name = f'mihomo-{target}-{VERSION}.' + ('zip' if member else 'gz')
            targets[target] = dict(archive=name, archive_size=len(raw), archive_sha256=sha(raw),
                                   sha256=sha(binary), size=len(binary), member=member)
            path = self.base / name
            path.write_bytes(raw)
            self.cores.append(path)
        pins = self.base / 'test-pins.json'
        pins.write_text(json.dumps(dict(version=VERSION, targets=targets)))
        self.enterContext(patch.object(dist, '_MANIFEST', pins))
        self.create(self.delivery, self.cores[:2])

    def create(self, folder, cores):
        delivery.create_delivery(folder, app=self.app, app_sha256=self.digest,
                                 app_version='3.1.0', archives=cores)

    def invoke(self, action, *, expect='ok', folder=None, digest=None, key=None,
               signature=None, seed=None, extra=()):
        args = [action, '--delivery', str(folder or self.delivery), '--app-sha256', digest or self.digest,
                '--public-key-file', str(key or self.public), '--signature', str(signature or self.sidecar), *extra]
        if action == 'sign':
            args.append('--key-stdin')
        stdin = io.TextIOWrapper(io.BytesIO(((seed or self.seed) + '\n').encode()))
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'stdin', stdin), redirect_stdout(out), redirect_stderr(err):
            code = cli.main(args)
        self.assertEqual(err.getvalue(), '')
        report = json.loads(out.getvalue())
        self.assertEqual(report['code'], expect, report)
        self.assertEqual(report['ok'], expect == 'ok')
        self.assertEqual(code, int(expect != 'ok'))
        for marker in ('PRIVATE', self.public_hex, self.seed, str(self.base)):
            self.assertNotIn(marker, out.getvalue())
        return report

    def test_detached_signature_survives_transfer_and_preserves_old_checks(self):
        before = {p: p.read_bytes() for p in self.delivery.rglob('*') if p.is_file()}
        signed = self.invoke('sign')
        self.assertEqual(before, {p: p.read_bytes() for p in self.delivery.rglob('*') if p.is_file()})
        raw = (self.delivery / delivery.MANIFEST).read_bytes()
        self.assertEqual(signed['manifest_sha256'], sha(raw))
        self.key.public_key().verify(self.sidecar.read_bytes(), cli.DOMAIN + raw)
        transferred = self.base / 'transferred'
        shutil.copytree(self.delivery, transferred)
        self.assertTrue(delivery.verify_delivery(transferred, app_sha256=self.digest)['ok'])
        result = self.invoke('verify', folder=transferred, extra=('--app-version', '3.1.0'))
        self.assertEqual(result['key_sha256'], sha(bytes.fromhex(self.public_hex)))
        self.invoke('verify', digest='0' * 64, expect='app_mismatch')
        self.invoke('verify', extra=('--app-version', '3.1.1'), expect='version_mismatch')
        self.invoke('verify', extra=('--portable-zip',), expect='invalid_portable_zip')

    def test_same_app_other_valid_platform_selection_fails(self):
        self.invoke('sign')
        other = self.base / 'other'
        self.create(other, self.cores[2:4])
        self.assertTrue(delivery.verify_delivery(other, app_sha256=self.digest)['ok'])
        self.invoke('verify', folder=other, expect='invalid_signature')

    def test_signature_covers_cpu_choice_and_legacy_guides_still_verify(self):
        self.invoke('sign')
        extra = add_compatible(dist._MANIFEST, self.base)
        self.invoke('verify')
        other = self.base / 'mixed'
        target = 'darwin-amd64-compatible'
        self.create(other, [*self.cores[:2], extra[target]])
        self.invoke('verify', folder=other, expect='invalid_signature')
        signature = self.base / 'mixed.sig'
        self.invoke('verify', folder=other, signature=signature, expect='signature_missing')
        self.invoke('sign', folder=other, signature=signature)
        self.assertIn(target, self.invoke('verify', folder=other, signature=signature)['platforms'])
        guide = other / delivery.GUIDE_TEXT
        guide.write_bytes(guide.read_bytes().replace(b'--cpu compatible', b'--cpu standard'))
        self.invoke('verify', folder=other, signature=signature, expect='guide_mismatch')

    def test_tamper_each_component(self):
        self.invoke('sign')
        for path, error in (
                (self.delivery / 'app' / self.app.name, 'app_mismatch'),
                (self.delivery / 'cores' / self.cores[0].name, 'archive_mismatch'),
                (self.delivery / 'cores' / kit.LISTING, 'listing_mismatch'),
                (self.delivery / delivery.GUIDE_TEXT, 'guide_mismatch'),
                (self.delivery / delivery.GUIDE_HTML, 'guide_mismatch'),
                (self.delivery / delivery.MANIFEST, 'manifest_mismatch')):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(original + b'!')
                self.invoke('verify', expect=error)
                path.write_bytes(original)

    def test_key_and_signature_refusals(self):
        self.invoke('verify', expect='signature_missing')
        other = Ed25519PrivateKey.generate()
        self.invoke('sign', seed=other.private_bytes_raw().hex(), expect='private_key_mismatch')
        self.invoke('sign', seed='not a seed', expect='invalid_private_key')
        self.assertFalse(self.sidecar.exists())
        self.invoke('sign')
        original = self.sidecar.read_bytes()
        self.invoke('sign', expect='signature_exists')
        self.assertEqual(original, self.sidecar.read_bytes())
        self.sidecar.write_bytes(original[:-1])
        self.invoke('verify', expect='invalid_signature')
        self.sidecar.write_bytes(original)
        self.public.write_text(other.public_key().public_bytes_raw().hex())
        self.invoke('verify', expect='invalid_signature')
        self.public.write_text('broken')
        self.invoke('verify', expect='invalid_public_key')

    def test_rejects_internal_paths_and_links(self):
        self.invoke('sign', signature=self.delivery / 'cores' / 'proof', expect='external_file_required')
        self.invoke('sign', key=self.delivery / delivery.MANIFEST, expect='external_file_required')
        self.assertFalse((self.delivery / 'cores' / 'proof').exists())
        if os.name == 'posix':
            alias = self.base / 'alias'
            alias.symlink_to(self.public)
            self.invoke('sign', key=alias, expect='unsafe_path')
            alias.unlink()
            alias.symlink_to(self.sidecar)
            self.invoke('sign', signature=alias, expect='unsafe_path')
        self.assertFalse(self.sidecar.exists())

    def test_changed_after_ordinary_verification_is_not_signed(self):
        verify = delivery.verify_delivery

        def replace(*args, **kwargs):
            result = verify(*args, **kwargs)
            (self.delivery / 'app' / self.app.name).write_bytes(b'replaced')
            return result

        with patch.object(delivery, 'verify_delivery', side_effect=replace):
            self.invoke('sign', expect='changed_file')
        self.assertFalse(self.sidecar.exists())

    def test_module_cli_in_separate_process_with_temporary_pins(self):
        # The real -m entry point reads packaged pins. Give this process only
        # a private copy of application modules with the synthetic manifest.
        package = self.base / 'source/proxy_workbench'
        package.mkdir(parents=True)
        for name, source in module_tree.modules(PACKAGE).items():
            (package / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(source, package / name)
        shutil.copyfile(self.base / 'test-pins.json', package / 'vpn-cores.json')
        guard = Path(__file__).resolve().parents[1] / 'fixtures/offline'
        env = dict(os.environ, HOME=str(self.base), PYTHONDONTWRITEBYTECODE='1',
                   PYTHONPATH=os.pathsep.join((str(guard), str(package.parent))))
        for action in ('sign', 'verify'):
            argv = [sys.executable, '-P', '-m', 'proxy_workbench.delivery_signature', action,
                    '--delivery', self.delivery, '--app-sha256', self.digest,
                    '--public-key-file', self.public, '--signature', self.sidecar]
            if action == 'sign':
                argv.append('--key-stdin')
            result = subprocess.run(argv, env=env, cwd=self.base, timeout=30, capture_output=True,
                                    input=(self.seed + '\n').encode() if action == 'sign' else b'')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)['ok'])
            self.assertNotIn(self.seed.encode(), result.stdout + result.stderr)
            self.assertNotIn(self.public_hex.encode(), result.stdout + result.stderr)

    def test_cli_rejects_key_arguments_and_never_echoes_unknown_input(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as caught:
            cli.main(['sign', '--private-key', 'sensitive-placeholder'])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(out.getvalue(), '')
        self.assertNotIn('sensitive-placeholder', err.getvalue())
