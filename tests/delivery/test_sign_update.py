"""Signer round trip into the preview. Ephemeral keys and temporary fixtures only."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.base.branding import PRODUCT_VERSION, PROJECT_URL
from tests.support.offline_guard import offline_network


spec = importlib.util.spec_from_file_location(
    'sign_update', Path(__file__).resolve().parents[2] / 'packaging' / 'sign_update.py')
signer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signer)

VERSION = f"{int(PRODUCT_VERSION.split('.')[0]) + 1}.0.0"


def dmg():
    return b'fixture' + b'koly' + bytes(6) + b'\x02\x00' + bytes(500)


def pe():
    stub = bytearray(256)
    stub[:2], stub[60], stub[64:70], stub[86], stub[88:90] = b'MZ', 64, b'PE\0\0L\1', 2, b'\x0b\x01'
    return bytes(stub)


class SignUpdate(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'fixture-data'
        self.data.mkdir()
        db.migrate(self.data / db.DB_FILENAME)
        self.artifact = self.home / f'proxy-workbench-{VERSION}-macos-arm64.dmg'
        self.artifact.write_bytes(dmg())
        self.output = self.home / 'update.json'
        # Ephemeral per-test key, never a deployment trust root.
        key = Ed25519PrivateKey.generate()
        self.seed = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                      serialization.NoEncryption()).hex()
        self.public = key.public_key().public_bytes_raw().hex()
        self.schema = ['--min-data-schema', '1', '--max-data-schema', str(db.SCHEMA_VERSION),
                       '--target-data-schema', str(db.SCHEMA_VERSION)]

    def files(self):
        return {item.name: item.read_bytes() for item in self.home.iterdir() if item.is_file()}

    def run_signer(self, *extra, stdin=None, artifact=None, schema=None, public=None):
        args = ['--artifact', str(artifact or self.artifact), *(schema or self.schema)]
        if public != '':
            args += ['--public-key', public or self.public]
        args += list(extra)
        out, err = io.StringIO(), io.StringIO()
        with patch.object(signer.sys, 'stdin', io.StringIO(self.seed + '\n' if stdin is None else stdin)), \
                patch.object(signer.getpass, 'getpass', side_effect=AssertionError('unexpected prompt')), \
                redirect_stdout(out), redirect_stderr(err):
            code = signer.main(args)
        for stream in (out.getvalue(), err.getvalue()):
            self.assertNotIn(self.seed, stream)
            self.assertNotIn(self.seed.upper(), stream)
            self.assertNotIn(str(self.home), stream)
        result = json.loads(out.getvalue())
        self.assertEqual(code, int(not result['ok']))
        return result

    def sign(self, *extra, **kwargs):
        return self.run_signer('--sign', '--output', str(self.output), '--key-stdin', *extra, **kwargs)

    def preview(self, *, system='darwin', machine='arm64', artifact=None):
        out = io.StringIO()
        args = ['--manifest', str(self.output), '--artifact', str(artifact or self.artifact),
                '--data', str(self.data), '--publisher-key', self.public]
        with patch.object(check.sys, 'platform', system), \
                patch.object(check, '_windows_x64_available', return_value=machine.lower() in ('amd64', 'x86_64')), \
                patch.object(check.platform, 'machine', return_value=machine), \
                patch.object(desktop, 'apply_update', side_effect=AssertionError('unexpected install')), \
                redirect_stdout(out):
            check.main(args)
        return json.loads(out.getvalue())

    def test_dry_run_writes_nothing_and_signed_manifest_passes_preview(self):
        before = self.files()
        result = self.run_signer()
        self.assertEqual((result['code'], result['signed'], result['written']), ('dry_run', False, False))
        self.assertEqual(result['fields']['url'],
                         f'{PROJECT_URL}/releases/download/v{VERSION}/{self.artifact.name}')
        self.assertEqual(result['fields']['size'], self.artifact.stat().st_size)
        self.assertEqual(result['fields']['sha256'], desktop.sha256_file(self.artifact))
        self.assertNotIn('signature', result['fields'])
        self.assertEqual(before, self.files())

        result = self.sign()
        self.assertEqual((result['code'], result['signed'], result['written']), ('signed', True, True))
        self.assertEqual(set(json.loads(self.output.read_text(encoding='utf-8'))), check.FIELDS)
        self.assertEqual(sorted(self.files()), sorted([*before, self.output.name]))
        preview = self.preview()
        self.assertEqual(preview['code'], 'preview_only')
        self.assertTrue(preview['publisher_verified'] and preview['package_verified'])

    def test_windows_installer_round_trip_and_hidden_prompt(self):
        self.artifact = self.home / f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        self.artifact.write_bytes(pe())
        out = io.StringIO()
        with patch.object(signer.getpass, 'getpass', return_value=self.seed) as prompt, redirect_stdout(out):
            code = signer.main(['--artifact', str(self.artifact), *self.schema, '--public-key', self.public,
                                '--sign', '--output', str(self.output)])
        self.assertEqual(code, 0)
        self.assertEqual(prompt.call_args.kwargs['stream'], signer.sys.stderr)
        self.assertNotIn(self.seed, out.getvalue())
        self.assertEqual(self.preview(system='win32', machine='AMD64')['code'], 'preview_only')
        # A Windows pointer is not accepted for a macOS host.
        self.assertEqual(self.preview()['code'], 'wrong_artifact_pointer')

    def test_secret_is_never_an_argument_and_flags_are_paired(self):
        base = ['--artifact', str(self.artifact), *self.schema]
        for extra in (['--private-key', self.seed], [f'--private-key={self.seed}'], ['--key', self.seed], ['--sign', '--public-key', self.public],
                      ['--sign', '--output', str(self.output)], ['--output', str(self.output)],
                      ['--key-stdin']):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exit_:
                signer.main(base + extra)
            self.assertEqual(exit_.exception.code, 2)
            self.assertNotIn(self.seed, err.getvalue())
        self.assertFalse(self.output.exists())

    def test_wrong_or_malformed_key_writes_nothing(self):
        other = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
        before = self.files()
        for stdin, public, code in ((None, other, 'private_key_mismatch'),
                                    ('zz' * 32 + '\n', None, 'invalid_private_key'),
                                    (self.seed[:-2] + '\n', None, 'invalid_private_key'),
                                    ('', None, 'private_key_required'),
                                    (None, 'abc', 'trusted_public_key_required')):
            result = self.sign(stdin=stdin, public=public)
            self.assertEqual(result['code'], code)
            self.assertFalse(result['written'])
        self.assertEqual(before, self.files())

    def test_unofficial_names_schemas_and_containers_are_refused(self):
        before = self.files()
        names = (f'proxy-workbench-v{VERSION}-macos-arm64.dmg', f'proxy-workbench-{VERSION}-linux-x64.tar.gz',
                 f'proxy-workbench-{VERSION}.1-macos-arm64.dmg', f'proxy-workbench-0{VERSION}-macos-arm64.dmg',
                 f'Proxy-Workbench-{VERSION}-macos-arm64.dmg', f'proxy-workbench-{VERSION}-macos-arm64.dmg.zip')
        for name in names:
            path = self.home / 'names' / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(dmg())
            self.assertEqual(self.sign(artifact=path)['code'], 'unsupported_artifact_name')
        for schema in (['1', '3', '4'], ['0', '5', '1'], ['3', '2', '2'], ['2', '5', '6']):
            args = ['--min-data-schema', schema[0], '--max-data-schema', schema[1], '--target-data-schema', schema[2]]
            self.assertEqual(self.sign(schema=args)['code'], 'invalid_schema_contract')
        self.artifact.write_bytes(b'x' * len(dmg()))
        self.assertEqual(self.sign()['code'], 'unexpected_container')
        swapped = self.home / 'names' / f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        swapped.write_bytes(dmg())
        self.assertEqual(self.sign(artifact=swapped)['code'], 'unexpected_container')
        self.assertFalse(self.output.exists())
        self.assertEqual(sorted(before), sorted(self.files()))

    def test_missing_empty_and_linked_artifacts_are_refused(self):
        empty = self.home / 'empty' / self.artifact.name
        empty.parent.mkdir()
        empty.touch()
        self.assertEqual(self.sign(artifact=empty)['code'], 'local_file_required')
        link = self.home / 'link' / self.artifact.name
        link.parent.mkdir()
        try:
            os.symlink(self.artifact, link)
        except OSError:  # Windows without the symlink privilege
            pass
        else:
            self.assertEqual(self.sign(artifact=link)['code'], 'local_file_required')
        self.assertEqual(self.sign(artifact=self.home / 'gone' / self.artifact.name)['code'], 'file_unavailable')
        self.assertFalse(self.output.exists())

    def test_existing_output_is_kept_and_no_secret_is_requested(self):
        self.output.write_bytes(b'previous manifest')
        with patch.object(signer, 'read_private_key', side_effect=AssertionError('secret requested')):
            self.assertEqual(self.sign()['code'], 'output_exists')
            self.assertEqual(self.sign('--output', str(self.artifact))['code'], 'output_exists')
        self.assertEqual(self.output.read_bytes(), b'previous manifest')
        self.assertEqual(self.artifact.read_bytes(), dmg())

    def test_change_during_signing_or_failed_write_leaves_no_file(self):
        real = signer.sign

        def tamper(*args):
            payload = real(*args)
            self.artifact.write_bytes(dmg() + b'appended')
            return payload
        with patch.object(signer, 'sign', side_effect=tamper):
            self.assertEqual(self.sign()['code'], 'changed_during_check')
        self.artifact.write_bytes(dmg())
        with patch.object(signer.os, 'link', side_effect=OSError('read-only')):
            self.assertEqual(self.sign()['code'], 'file_unavailable')
        with patch.object(signer.os, 'link', side_effect=FileExistsError):
            self.assertEqual(self.sign()['code'], 'output_exists')
        self.assertEqual(sorted(self.files()), [self.artifact.name])

    def test_edited_signed_manifest_is_refused_by_preview(self):
        self.assertTrue(self.sign()['ok'])
        payload = json.loads(self.output.read_text(encoding='utf-8'))
        payload['target_data_schema'] = 1
        self.output.write_text(json.dumps(payload), encoding='utf-8')
        self.assertEqual(self.preview()['code'], 'invalid_publisher_signature')


if __name__ == '__main__':
    unittest.main()
