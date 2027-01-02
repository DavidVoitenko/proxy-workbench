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

from proxy_workbench import __main__ as entry
from proxy_workbench.delivery import release_provenance as origin


TAG = 'v9.8.7'
COMMIT = 'abcdef01' * 5
SCRIPT = Path(__file__).resolve().parents[2] / 'packaging/verify_release_offline.py'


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
        self.assertTrue(kwargs['offline'])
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

    def installed(self, action, *extra, commit=COMMIT, code=0):
        self.action = action
        self.checked.clear()
        args = ['verify-release', action, TAG, str(self.folder), '--commit', commit,
                '--proof', str(self.proof), '--json', *extra]
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(entry.main(args), code)
        report = json.loads(output.getvalue())
        self.assertEqual(report['ok'], code == 0)
        self.assertEqual(report['offline'], action == 'check')
        self.assertFalse(report['publisher_verified'])
        self.assertFalse(report['malware_scan_performed'])
        self.assertEqual(report['verified_files'], sorted(self.assets) if code == 0 else [])
        self.assertNotIn(str(self.home), output.getvalue())
        return report

    def test_installed_and_checkout_commands_share_the_proof_in_both_directions(self):
        saved = self.installed('save', commit=COMMIT.upper())
        pin = sha(self.proof.read_bytes())
        self.assertEqual(saved['proof_sha256'], pin)
        self.cli('check', pin=pin)
        self.proof = self.home / 'saved by checkout.json'
        pin = self.save()
        checked = self.installed('check', '--proof-sha256', pin.upper())
        self.assertEqual(checked['proof_sha256'], pin)
        self.assertEqual(checked['commit'], COMMIT)
        self.assertEqual(self.checked, sorted(self.assets))

    def test_installed_check_rejects_invalid_targets_before_invoking_gh(self):
        pin = self.save()
        with patch.object(origin, 'gh') as gh:
            for commit, supplied in [(COMMIT[:8], pin), ('0' * 40, pin), (COMMIT, '0' * 64)]:
                result = self.installed('check', '--proof-sha256', supplied, commit=commit, code=1)
                self.assertNotIn('proof_sha256', result)
            (self.folder / origin.CATALOG).write_text('{}')
            self.installed('check', '--proof-sha256', pin, code=1)
            gh.assert_not_called()

    def test_installed_check_never_retries_a_failed_attestation_online(self):
        pin = self.save()
        with patch.object(origin, 'gh', side_effect=origin.VerificationError('attestation', origin.INDEX)) as gh:
            result = self.installed('check', '--proof-sha256', pin, code=1)
            self.assertEqual(result['code'], 'attestation')
            self.assertEqual(result['failed_file'], origin.INDEX)
            gh.assert_called_once()
            self.assertTrue(gh.call_args.kwargs['offline'])

    def test_proof_cli_rejects_ambiguous_or_missing_arguments(self):
        args = [TAG, str(self.folder), '--commit', COMMIT, '--proof', str(self.proof)]
        pin = ['--proof-sha256', 'a' * 64]
        for action, options in [('save', args + pin), ('check', args),
                                ('check', args + ['--proof-sha256', 'g' * 64]),
                                ('check', args + ['--proof-sha', pin[-1]]),
                                ('check', args + pin + pin), ('check', args + pin + ['--commit', COMMIT]),
                                ('check', args[:2] + args[4:] + pin)]:
            with (self.subTest(options=options), redirect_stderr(io.StringIO()),
                  self.assertRaises(SystemExit) as error):
                entry.main(['verify-release', action, *options])
            self.assertEqual(error.exception.code, 2)
        origin.gh.assert_not_called()

    def test_legacy_online_file_and_folder_still_use_live_verification(self):
        for target in ([str(self.folder / 'proxy-workbench-cli.exe')], ['--all', str(self.folder)]):
            names = sorted(self.assets) if target[0] == '--all' else sorted([origin.INDEX, Path(target[0]).name])
            with (patch.object(origin, 'release_info', return_value=(COMMIT, {k: sha(v) for k, v in self.assets.items()})),
                  patch.object(origin, 'gh') as gh, redirect_stdout(io.StringIO()) as output):
                code = entry.main(['verify-release', TAG, *target, '--commit', COMMIT, '--json'])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output.getvalue())['verified_files'], names)
            self.assertEqual([Path(call.args[2]).name for call in gh.call_args_list], names)
            self.assertTrue(all('--bundle' not in call.args for call in gh.call_args_list))


class OfflineChildTests(unittest.TestCase):
    def test_offline_gh_requires_local_evidence_and_isolates_proxy_environment(self):
        with tempfile.TemporaryDirectory() as home:
            executable = Path(home) / ('gh.exe' if os.name == 'nt' else 'gh')
            executable.touch(mode=0o700)
            with (patch.dict(os.environ, PATH=home, NO_PROXY='*', HTTPS_PROXY='http://example.invalid'),
                  patch.object(origin.subprocess, 'run') as run):
                for args in [('api', 'anything'), ('attestation', 'verify', 'file', '--bundle', 'bundle')]:
                    with self.assertRaises(origin.VerificationError):
                        origin.gh(*args, offline=True)
                run.assert_not_called()
                origin.verify_tagged_bundle(Path('file'), Path('bundle'), Path('root'),
                                            repository=origin.REPOSITORY, workflow=origin.WORKFLOW,
                                            commit=COMMIT, tag=TAG)
                run.assert_called_once()
                env = run.call_args.kwargs['env']
                self.assertEqual(env['GH_NO_UPDATE_NOTIFIER'], '1')
                self.assertEqual(env['GH_NO_EXTENSION_UPDATE_NOTIFIER'], '1')
                self.assertEqual(env['GH_TELEMETRY'], 'false')
                for key in ('NO_PROXY', 'no_proxy'):
                    self.assertEqual(env[key], '')
                for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
                    self.assertEqual(env[key], 'http://127.0.0.1:0')
                self.assertEqual(os.environ['NO_PROXY'], '*')
                self.assertEqual(os.environ['HTTPS_PROXY'], 'http://example.invalid')


class AndroidCompatibilityTests(unittest.TestCase):
    def _synthetic_release(self, tag, digests, *, uploader='github-actions[bot]'):
        return dict(tag_name=tag, draft=False, assets=[
            dict(name=name, state='uploaded',
                 uploader=dict(login=uploader), digest='sha256:' + digest)
            for name, digest in digests.items()])

    def _write_proof(self, path, tag, digests):
        proof = dict(format='release-attestations-v1', tag=tag, commit=COMMIT, digests=digests,
                     root='{"test":"root"}\n',
                     bundles={name: json.dumps({'test': digest}) + '\n' for name, digest in digests.items()})
        raw = json.dumps(proof, sort_keys=True, separators=(',', ':')).encode('utf-8')
        path.write_bytes(raw)
        return sha(raw)

    def test_android_assets_start_strictly_at_v333(self):
        for tag in ('v3.1.0', 'v3.2.0', 'v3.3.2', 'v3.3.2rc1',
                    'v3.3.3a1', 'v3.3.3b1', 'v3.3.3rc1', 'v3.4.0a1'):
            with self.subTest(tag=tag):
                self.assertFalse(origin.includes_android(tag))
                self.assertEqual(origin.platforms_for_tag(tag), origin.BASE_PLATFORMS)
                names = origin.asset_names(tag)
                self.assertEqual(len(names), 22)
                self.assertFalse(any(name.endswith(('.apk', '.apk.sha256')) for name in names))
                self.assertEqual(origin.asset_names(tag, ('android-arm64',)), set())
        for tag in ('v3.3.3', 'v3.3.4', 'v3.10.0', 'v9.8.7'):
            with self.subTest(tag=tag):
                self.assertTrue(origin.includes_android(tag))
                more = tag == 'v9.8.7'  # 4.0.0 adds the packages for armv7 and x86_64
                # 4.0.0 adds two more kinds of phones, 4.8.0 the programs for Windows on ARM and packages for Linux.
                self.assertEqual(origin.platforms_for_tag(tag), origin.PLATFORMS if more else (*origin.BASE_PLATFORMS, 'android-arm64'))
                apk = f'workbench-vpn-{tag[1:]}-android-arm64.apk'
                expected_android = {apk, apk + '.sha256'}
                names = origin.asset_names(tag)
                # 3.3.4 adds the Windows portable kit and two AppImages.
                self.assertEqual(len(names), 46 if more else 30 if origin.includes_portable(tag) else 24)
                self.assertTrue(expected_android <= names)
                self.assertEqual(origin.asset_names(tag, ('android-arm64',)), expected_android)
        for bad in ('3.3.3', 'v3.3', 'v3.3.3-dev'):
            with self.subTest(bad=bad), self.assertRaises(origin.VerificationError) as err:
                origin.includes_android(bad)
            self.assertEqual(err.exception.code, 'invalid_target')

    def test_release_digests_strict_for_v332_and_v333(self):
        old_digests = {name: sha(name.encode()) for name in origin.asset_names('v3.3.2')}
        old_digests[origin.INDEX] = sha(origin.checksum_bytes(old_digests))
        self.assertEqual(origin._release_digests('v3.3.2', self._synthetic_release('v3.3.2', old_digests))[0],
                         old_digests)
        with_old_apk = dict(old_digests, **{'workbench-vpn-3.3.2-android-arm64.apk': sha(b'apk'),
                                            'workbench-vpn-3.3.2-android-arm64.apk.sha256': sha(b'sum')})
        with_old_apk[origin.INDEX] = sha(origin.checksum_bytes(
            {k: v for k, v in with_old_apk.items() if k != origin.INDEX}))
        with self.assertRaises(origin.VerificationError) as err:
            origin._release_digests('v3.3.2', self._synthetic_release('v3.3.2', with_old_apk))
        self.assertEqual(err.exception.code, 'incomplete')

        new_digests = {name: sha(name.encode()) for name in origin.asset_names('v3.3.3')}
        new_digests[origin.INDEX] = sha(origin.checksum_bytes(new_digests))
        self.assertEqual(origin._release_digests('v3.3.3', self._synthetic_release('v3.3.3', new_digests))[0],
                         new_digests)
        without_apk = {k: v for k, v in new_digests.items() if not k.endswith(('.apk', '.apk.sha256'))}
        without_apk[origin.INDEX] = sha(origin.checksum_bytes(
            {k: v for k, v in without_apk.items() if k != origin.INDEX}))
        with self.assertRaises(origin.VerificationError) as err:
            origin._release_digests('v3.3.3', self._synthetic_release('v3.3.3', without_apk))
        self.assertEqual(err.exception.code, 'incomplete')
        bad_release = self._synthetic_release('v3.3.3', new_digests)
        for asset in bad_release['assets']:
            if asset['name'] == 'workbench-vpn-3.3.3-android-arm64.apk':
                asset['uploader']['login'] = 'manual-user'
        with self.assertRaises(origin.VerificationError) as err:
            origin._release_digests('v3.3.3', bad_release)
        self.assertEqual(err.exception.code, 'uploader')
        self.assertEqual(err.exception.name, 'workbench-vpn-3.3.3-android-arm64.apk')

        pre_tag = 'v3.3.3rc1'
        pre_digests = {name: sha(name.encode()) for name in origin.asset_names(pre_tag)}
        pre_digests[origin.INDEX] = sha(origin.checksum_bytes(pre_digests))
        self.assertEqual(origin._release_digests(pre_tag, self._synthetic_release(pre_tag, pre_digests))[0],
                         pre_digests)
        with_pre_apk = dict(pre_digests, **{'workbench-vpn-3.3.3rc1-android-arm64.apk': sha(b'apk'),
                                            'workbench-vpn-3.3.3rc1-android-arm64.apk.sha256': sha(b'sum')})
        with_pre_apk[origin.INDEX] = sha(origin.checksum_bytes(
            {k: v for k, v in with_pre_apk.items() if k != origin.INDEX}))
        with self.assertRaises(origin.VerificationError) as err:
            origin._release_digests(pre_tag, self._synthetic_release(pre_tag, with_pre_apk))
        self.assertEqual(err.exception.code, 'incomplete')

    def test_offline_android_platform_check_and_legacy_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            apk = 'workbench-vpn-3.3.3-android-arm64.apk'
            selected = {apk, apk + '.sha256', origin.INDEX}
            assets = {name: name.encode() for name in origin.asset_names('v3.3.3')}
            digests = {name: sha(data) for name, data in assets.items()}
            assets[origin.INDEX] = origin.checksum_bytes(digests)
            digests[origin.INDEX] = sha(assets[origin.INDEX])
            folder = home / 'android'
            folder.mkdir()
            for name in selected:
                (folder / name).write_bytes(assets[name])
            proof_path = home / 'proof-333.json'
            pin = self._write_proof(proof_path, 'v3.3.3', digests)
            checked = []

            def fake_gh(*args, **kwargs):
                self.assertEqual(args[:2], ('attestation', 'verify'))
                self.assertTrue(kwargs['offline'])
                options = dict(zip(args[3::2], args[4::2]))
                self.assertEqual(options['--repo'], origin.REPOSITORY)
                self.assertEqual(options['--signer-workflow'], origin.WORKFLOW)
                self.assertEqual(options['--source-digest'], COMMIT)
                self.assertEqual(options['--source-ref'], 'refs/tags/v3.3.3')
                self.assertEqual(options['--predicate-type'], origin.PREDICATE)
                self.assertEqual(Path(options['--custom-trusted-root']).read_bytes(), b'{"test":"root"}\n')
                name = Path(args[2]).name
                self.assertEqual(json.loads(Path(options['--bundle']).read_bytes()), {'test': digests[name]})
                checked.append(name)
                return b''

            with patch.object(origin, 'gh', side_effect=fake_gh), redirect_stdout(io.StringIO()) as output:
                code = entry.main(['verify-release', 'check', 'v3.3.3', str(folder),
                                   '--platform', 'android-arm64', '--commit', COMMIT,
                                   '--proof', str(proof_path), '--proof-sha256', pin, '--json'])
            self.assertEqual(code, 0, output.getvalue())
            report = json.loads(output.getvalue())
            self.assertTrue(report['ok'])
            self.assertEqual(report['platforms'], ['android-arm64'])
            self.assertEqual(report['verified_files'], sorted(selected))
            self.assertEqual(checked, sorted(selected))

            for rejected_tag, subdir, proof_name in (('v3.3.2', 'legacy', 'proof-332.json'),
                                                     ('v3.3.3rc1', 'prerelease', 'proof-333rc1.json')):
                rejected_assets = {name: name.encode() for name in origin.asset_names(rejected_tag)}
                rejected_digests = {name: sha(data) for name, data in rejected_assets.items()}
                rejected_digests[origin.INDEX] = sha(origin.checksum_bytes(rejected_digests))
                rejected_dir = home / subdir
                rejected_dir.mkdir()
                rejected_proof = home / proof_name
                rejected_pin = self._write_proof(rejected_proof, rejected_tag, rejected_digests)
                with patch.object(origin, 'gh') as gh:
                    for flags in (['--platform', 'android-arm64'],
                                  ['--platform', 'linux', '--platform', 'android-arm64']):
                        with self.subTest(tag=rejected_tag, flags=flags), redirect_stdout(io.StringIO()) as output:
                            code = entry.main(['verify-release', 'check', rejected_tag, str(rejected_dir), *flags,
                                               '--commit', COMMIT, '--proof', str(rejected_proof),
                                               '--proof-sha256', rejected_pin, '--json'])
                        self.assertEqual(code, 1)
                        report = json.loads(output.getvalue())
                        self.assertFalse(report['ok'])
                        self.assertEqual(report['code'], 'local_files')
                    gh.assert_not_called()
