"""Exercise the release proof CLI against synthetic GitHub CLI responses."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import release_provenance as origin


TAG = 'v9.8.7'
COMMIT = 'abcdef01' * 5
SCRIPT = Path(__file__).resolve().parents[1] / 'packaging/verify_release_offline.py'


def sha(data):
    return hashlib.sha256(data).hexdigest()


class OfflineReleaseTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.home / 'my release'
        self.folder.mkdir()
        self.proof = self.home / 'proof.json'
        self.assets = {name: name.encode() for name in origin.asset_names(TAG)}
        self.assets[origin.INDEX] = origin.checksum_bytes({k: sha(v) for k, v in self.assets.items()})
        for name, data in self.assets.items():
            (self.folder / name).write_bytes(data)
        self.remote = dict(tag_name=TAG, draft=False, assets=[
            dict(name=name, state='uploaded', uploader=dict(login='github-actions[bot]'), digest='sha256:' + sha(data))
            for name, data in self.assets.items()])
        self.checked = []
        self.after_verify = lambda: None
        self.enterContext(patch.object(origin, 'gh', side_effect=self.gh))

    def gh(self, *args, **kwargs):
        if self.action == 'check':
            self.assertEqual(args[:2], ('attestation', 'verify'), 'offline lookup attempted')
        if args[0] == 'api':
            base = f'repos/{origin.REPOSITORY}/'
            if args[-1] == base + 'git/ref/tags/' + TAG:
                return json.dumps(dict(ref='refs/tags/' + TAG, object=dict(type='commit', sha=COMMIT))).encode()
            self.assertEqual(args[-1], base + 'releases/tags/' + TAG)
            return json.dumps(self.remote).encode()
        if args == ('attestation', 'trusted-root'):
            return b'{"test":"root"}\n'
        path = Path(args[2])
        self.assertIn(path.name, self.assets)
        self.assertTrue(path.is_absolute())
        digest = sha(path.read_bytes())
        options = dict(zip(args[3::2], args[4::2]))
        self.assertEqual(options['--repo'], origin.REPOSITORY)
        self.assertEqual(options['--predicate-type'], 'https://slsa.dev/provenance/v1')
        if args[:2] == ('attestation', 'download'):
            self.assertFalse(Path.cwd().samefile(self.folder))
            filename = 'sha256' + ('-' if os.name == 'nt' else ':') + digest + '.jsonl'
            Path(filename).write_bytes(json.dumps({'test': digest}).encode() + b'\n')
            return b''
        self.assertEqual(args[:2], ('attestation', 'verify'))
        self.assertEqual(options['--source-ref'], 'refs/tags/' + TAG)
        self.assertEqual(options['--source-digest'], COMMIT)
        self.assertEqual(options['--signer-workflow'], origin.WORKFLOW)
        self.assertEqual(Path(options['--custom-trusted-root']).read_bytes(), b'{"test":"root"}\n')
        self.checked.append(path.name)
        if json.loads(Path(options['--bundle']).read_bytes()) != {'test': digest}:
            raise origin.VerificationError(kwargs['failure'], kwargs['name'])
        self.after_verify()
        return b''

    def cli(self, action, *, pin=None, code=0, commit=COMMIT):
        self.action = action
        self.checked.clear()
        argv = [str(SCRIPT), action, TAG, str(self.folder), '--commit', commit, '--proof', str(self.proof)]
        if pin:
            argv += ['--proof-sha256', pin]
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(sys, 'argv', argv), patch.object(sys, 'path', sys.path.copy()),
              redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as result):
            runpy.run_path(str(SCRIPT), run_name='__main__')
        self.assertEqual(result.exception.code, code, err.getvalue())
        if code:
            self.assertFalse(out.getvalue())
            self.assertTrue(err.getvalue())
        else:
            self.assertEqual(self.checked, sorted(self.assets))
        return out.getvalue()

    def save(self):
        out = self.cli('save')
        pin = sha(self.proof.read_bytes())
        self.assertIn(pin, out)
        return pin

    def test_round_trip_and_refuse_overwrite(self):
        pin = self.save()
        self.cli('check', pin=pin)
        self.cli('save', code=1)
        self.assertEqual(sha(self.proof.read_bytes()), pin)
        self.cli('check', pin=pin, commit='0' * 40, code=1)
        self.assertFalse(self.checked)

    def test_wrong_root_pin_or_invalid_attestation(self):
        pin = self.save()
        proof = json.loads(self.proof.read_bytes())
        self.proof.write_text(json.dumps(dict(proof, root='another root')))
        self.cli('check', pin=pin, code=1)
        self.assertFalse(self.checked)
        proof['bundles'][origin.INDEX] = '{"test":"wrong digest"}'
        self.proof.write_text(json.dumps(proof))
        self.cli('check', pin=sha(self.proof.read_bytes()), code=1)
        self.assertIn(origin.INDEX, self.checked)

    def test_rewritten_asset_even_with_rewritten_index_and_stale_proof(self):
        pin = self.save()
        (self.folder / 'proxy-workbench-cli.exe').write_bytes(b'replacement')
        self.cli('check', pin=pin, code=1)
        sums = {p.name: sha(p.read_bytes()) for p in self.folder.iterdir()}
        (self.folder / origin.INDEX).write_bytes(origin.checksum_bytes(sums))
        self.cli('check', pin=pin, code=1)
        self.assertFalse(self.checked)

    def test_uploader_changed_during_save(self):
        def replace():
            self.remote['assets'][0]['uploader']['login'] = 'another-person'
        self.after_verify = replace
        self.cli('save', code=1)
        self.assertEqual(len(self.checked), len(self.assets))
        self.assertFalse(self.proof.exists())

    def test_extra_missing_or_changed_file(self):
        pin = self.save()
        extra = self.folder / 'unrelated.txt'
        extra.write_bytes(b'other')
        self.cli('check', pin=pin, code=1)
        extra.unlink()
        index = self.folder / origin.INDEX
        index.unlink()
        self.cli('check', pin=pin, code=1)
        index.write_bytes(self.assets[origin.INDEX])

        def replace():
            if len(self.checked) == len(self.assets):
                index.write_bytes(b'too late')
        self.after_verify = replace
        self.cli('check', pin=pin, code=1)
        self.assertEqual(len(self.checked), len(self.assets))

    def test_invalid_or_partial_proof(self):
        self.save()
        proof = json.loads(self.proof.read_bytes())
        del proof['bundles'][origin.INDEX]
        for data in [json.dumps(proof).encode(), b'{"root":1,"root":2}', b'null', b'{']:
            self.proof.write_bytes(data)
            self.cli('check', pin=sha(data), code=1)
            self.assertFalse(self.checked)
