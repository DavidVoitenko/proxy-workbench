"""Public staging CLI, synthetic release and gh double. No network or native installer."""
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.delivery import release_provenance as origin, update_preflight as check
from tests.delivery import test_mirror_update185 as staging
from tests.delivery.test_update_mirrors170 import digest


COMMIT = 'abcdef01' * 5


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class MirrorProof(unittest.TestCase):
    def setUp(self):
        # This fixture blocks network, process starts and installer calls.
        self.handoff = staging.MirrorHandoff()
        self.addCleanup(self.handoff.doCleanups)
        self.handoff.setUp()
        fx = self.fx = self.handoff.fx
        fx.transport.side_effect = AssertionError('staging must never download')
        fx.cache.mkdir(mode=0o700)
        fx.target.mkdir(mode=0o700)
        self.store(fx.target / origin.CATALOG, fx.catalog)
        self.select_host('darwin', 'arm64')

        self.tag = 'v' + fx.version
        self.index = fx.home / origin.INDEX
        self.proof = fx.home / 'proof.json'
        hashes = {name: digest(fx.assets.get(name, name.encode())) for name in origin.asset_names(self.tag)}
        self.index.write_bytes(origin.checksum_bytes(hashes))
        hashes[origin.INDEX] = digest(self.index.read_bytes())
        self.evidence = dict(format='release-attestations-v1', tag=self.tag, commit=COMMIT, digests=hashes,
                             root='synthetic root', bundles={name: 'test ' + h for name, h in hashes.items()})
        self.proof.write_bytes(json.dumps(self.evidence).encode())
        self.pin = digest(self.proof.read_bytes())

        # Intercept the process boundary, exercising the real offline command and environment.
        self.gh = fx.home / ('gh.exe' if os.name == 'nt' else 'gh')
        self.gh.write_bytes(b'not an executable')
        self.gh.chmod(0o700)
        self.enterContext(patch.object(os, 'get_exec_path', return_value=[str(fx.home)]))
        self.process = self.enterContext(patch.object(subprocess, 'run', side_effect=self.verify_bundle))
        self.verified = []
        self.after_verify = lambda: None

    @staticmethod
    def store(path, content):
        path.write_bytes(content)
        path.chmod(0o600)

    def select_host(self, system, machine):
        check.sys.platform = system
        self.fx.machine.return_value = machine
        self.fx.name = check._target(self.fx.version)
        self.artifact = self.fx.target / self.fx.name
        self.store(self.artifact, self.fx.assets[self.fx.name])
        self.package = self.handoff.folder / self.fx.name

    def verify_bundle(self, argv, **kwargs):
        self.assertEqual(argv[:3], [self.gh, 'attestation', 'verify'])
        self.assertTrue(kwargs['check'])
        env = kwargs['env']
        for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'):
            self.assertEqual(env[key], 'http://127.0.0.1:0')
        self.assertEqual(env['NO_PROXY'], '')
        self.assertEqual(env['GH_NO_UPDATE_NOTIFIER'], '1')
        path = Path(argv[3])
        self.assertIn(path, (self.index, self.artifact))
        options = dict(zip(argv[4::2], argv[5::2], strict=True))
        root = Path(options.pop('--custom-trusted-root')).read_bytes()
        bundle = Path(options.pop('--bundle')).read_bytes()
        self.assertEqual(options, {'--repo': origin.REPOSITORY, '--signer-workflow': origin.WORKFLOW,
                                   '--source-digest': COMMIT, '--source-ref': 'refs/tags/' + self.tag,
                                   '--predicate-type': origin.PREDICATE})
        self.verified.append(path.name)
        if root != b'synthetic root' or bundle != b'test ' + digest(path.read_bytes()).encode():
            raise subprocess.CalledProcessError(1, argv, stderr=b'PRIVATE')
        self.after_verify()
        return subprocess.CompletedProcess(argv, 0, stdout=b'')

    def options(self, *, pin=None, commit=COMMIT, adjacent=False):
        args = ['--proof', self.proof, '--proof-sha256', pin or self.pin, '--commit', commit]
        return args if adjacent else [*args, '--checksums', self.index]

    def stage(self, **options):
        self.verified.clear()
        report = self.handoff.stage(*self.options(**options))
        self.fx.transport.assert_not_called()
        if not report['ok']:
            self.assertFalse(report.get('origin_verified'))
            self.assertNotIn('origin', report)
        return report

    def test_explicit_list_one_mac_installer_and_desktop_continuation(self):
        (self.fx.target / origin.INDEX).write_bytes(b'ignore this unrelated list')
        result = self.stage(pin=self.pin.upper(), commit=COMMIT.upper())
        self.assertEqual(result['code'], 'update_staged')
        self.assertTrue(result['origin_verified'] and result['publisher_verified'] and result['package_verified'])
        self.assertFalse(result['backup_created'])
        self.assertEqual(result['next_action'], 'verify_local_package')
        self.assertEqual(self.verified, [origin.INDEX, self.artifact.name])
        self.assertEqual(result['origin'], dict(offline=True, repository=origin.REPOSITORY,
                         workflow=origin.WORKFLOW, tag=self.tag, commit=COMMIT, proof_sha256=self.pin,
                         verified_files=self.verified, checksums_sha256=digest(self.index.read_bytes())))
        self.assertEqual(result['sha256'], digest(self.artifact.read_bytes()))
        self.assertEqual(self.package.read_bytes(), self.artifact.read_bytes())
        self.assertEqual(set(self.handoff.folder.iterdir()), {self.package, self.handoff.catalog})
        self.handoff.verify_desktop()

    def test_windows_uses_adjacent_list_and_even_an_existing_copy_requires_fresh_proof(self):
        self.select_host('win32', 'AMD64')
        self.index = self.fx.target / origin.INDEX
        self.index.write_bytes(origin.checksum_bytes(self.evidence['digests']))
        self.assertTrue(self.stage(adjacent=True)['ok'])
        self.assertEqual(self.verified, [origin.INDEX, self.artifact.name])
        before = {p: check._stamp(p) for p in self.handoff.folder.iterdir()}
        self.gh.unlink()
        self.assertEqual(self.stage(adjacent=True)['code'], 'origin_gh_missing')
        self.assertEqual({p: check._stamp(p) for p in self.handoff.folder.iterdir()}, before)
        self.assertEqual(self.verified, [])
        ordinary = self.handoff.stage()
        self.assertTrue(ordinary['ok'])
        self.assertNotIn('origin', ordinary)
        self.assertNotIn('origin_verified', ordinary)

    def test_reject_incomplete_repeated_and_nonstaging_options_before_any_action(self):
        opts = self.options()
        base = ['--stage-version', self.fx.version, '--cache', self.fx.cache, '--data', self.handoff.data,
                '--confirm-sha256', digest(self.fx.catalog)]
        invalid = [opts[2:], opts[:2], opts[:4] + opts[6:], self.options(pin='PRIVATE'),
                   self.options(commit='123'), opts[:-1] + ['PRIVATE']]
        invalid.extend(opts + opts[i:i + 2] for i in range(0, len(opts), 2))
        commands = [base + bad for bad in invalid]
        commands.extend([['--fetch-version', self.fx.version, '--mirror', 'gcs:test-first',
                          '--cache', self.fx.cache, '--publisher-key', self.fx.public,
                          '--confirm-sha256', digest(self.fx.catalog), *opts],
                         ['--inspect-handoff', '--data', self.handoff.data, *opts],
                         ['--catalog', 'PRIVATE', '--release-dir', 'PRIVATE', '--data', self.handoff.data, *opts]])
        for args in commands:
            with self.subTest(args=args), redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                entry.main(['update-preflight', *map(str, args)])
            self.assertEqual(exc.exception.code, 2)
            self.assertNotIn('PRIVATE', err.getvalue())
        self.process.assert_not_called()
        self.fx.transport.assert_not_called()
        self.assertFalse(self.handoff.folder.exists())

    def test_bad_release_or_pins_never_reach_gh_or_write_to_desktop(self):
        self.assertEqual(self.stage(pin='0' * 64)['code'], 'origin_invalid_proof')
        self.assertEqual(self.stage(commit='0' * 40)['code'], 'origin_invalid_proof')
        before = self.proof.read_bytes()
        for bad in (dict(self.evidence, tag='v0.0.1'), dict(self.evidence, bundles={}),
                    dict(self.evidence, digests={}), {'ok': True, 'verified_files': [self.fx.name]}):
            self.proof.write_bytes(json.dumps(bad).encode())
            self.assertEqual(self.stage(pin=digest(self.proof.read_bytes()))['code'], 'origin_invalid_proof')
        self.proof.write_bytes(before)
        self.assertEqual(self.handoff.stage(*self.options(), pin='0' * 64)['code'], 'catalog_mismatch')
        self.assertEqual(self.handoff.stage(*self.options(), '--publisher-key', 'f' * 64)['code'],
                         'publisher_key_mismatch')
        (self.fx.target / origin.INDEX).write_bytes(self.index.read_bytes())
        self.index.write_bytes(b'wrong')
        self.assertEqual(self.stage()['code'], 'origin_mismatch')
        self.index.unlink()
        self.assertEqual(self.stage()['code'], 'origin_local_files')
        self.process.assert_not_called()
        self.assertFalse(self.handoff.folder.exists())

    def test_signed_installer_must_be_the_exact_attested_asset(self):
        hashes = self.evidence['digests']
        other = next(name for name in self.fx.assets if name != self.fx.name)
        hashes[self.fx.name] = hashes[other]
        self.evidence['bundles'][self.fx.name] = self.evidence['bundles'][other]
        self.index.write_bytes(origin.checksum_bytes(hashes))
        hashes[origin.INDEX] = digest(self.index.read_bytes())
        self.evidence['bundles'][origin.INDEX] = 'test ' + hashes[origin.INDEX]
        self.proof.write_bytes(json.dumps(self.evidence).encode())
        self.assertEqual(self.stage(pin=digest(self.proof.read_bytes()))['code'], 'origin_mismatch')
        self.process.assert_not_called()
        self.assertFalse(self.handoff.folder.exists())

    def test_bad_cache_or_linked_evidence_stops_before_gh(self):
        self.select_host('darwin', 'x86_64')
        self.artifact.write_bytes(b'wrong')
        self.assertEqual(self.stage()['code'], 'artifact_mismatch')
        self.store(self.artifact, self.fx.assets[self.fx.name])
        alias = self.fx.home / 'linked'
        for path in (self.index, self.proof):
            os.link(path, alias)
            self.assertEqual(self.stage()['code'], 'origin_local_files')
            alias.unlink()
        self.process.assert_not_called()
        self.assertFalse(self.handoff.folder.exists())
        self.assertTrue(self.stage()['ok'])
        self.assertEqual(self.verified, [origin.INDEX, self.artifact.name])

    def test_each_attestation_and_gh_must_succeed_without_fallback(self):
        for name in (self.fx.name, origin.INDEX):
            bad = dict(self.evidence, bundles={**self.evidence['bundles'], name: 'wrong'})
            self.proof.write_bytes(json.dumps(bad).encode())
            self.assertEqual(self.stage(pin=digest(self.proof.read_bytes()))['code'], 'origin_attestation')
            self.assertEqual(self.verified[-1], name)
        self.proof.write_bytes(json.dumps(self.evidence).encode())
        self.process.side_effect = subprocess.TimeoutExpired('gh', 60)
        self.assertEqual(self.stage()['code'], 'origin_attestation')
        self.gh.unlink()
        self.assertEqual(self.stage()['code'], 'origin_gh_missing')
        self.assertFalse(self.handoff.folder.exists())

    def test_change_during_final_attestation_prevents_any_publication(self):
        for path in (self.proof, self.index, self.artifact):
            with self.subTest(path=path):
                original = path.read_bytes()

                def replace():
                    if len(self.verified) == 2:
                        path.write_bytes(b'changed')

                self.after_verify = replace
                self.assertFalse(self.stage()['ok'])
                self.assertEqual(len(self.verified), 2)
                self.assertFalse(self.handoff.folder.exists())
                path.write_bytes(original)

    def test_change_after_gh_during_local_copy_prevents_publication(self):
        verify = check._verify_package
        for path in (self.proof, self.index, self.artifact):
            with self.subTest(path=path):
                original = path.read_bytes()

                def replace(tmp, candidate):
                    stamp = verify(tmp, candidate)
                    if tmp.parent.name.startswith('.pwb-kit-'):
                        path.write_bytes(b'changed')
                    return stamp

                with patch.object(check, '_verify_package', side_effect=replace):
                    self.assertEqual(self.stage()['code'], 'changed_during_check')
                self.assertEqual(len(self.verified), 2)
                self.assertEqual(list(self.handoff.folder.iterdir()), [])
                path.write_bytes(original)

    def test_change_when_publishing_either_file_withdraws_only_new_links(self):
        link = os.link

        def fail_at(step, path):
            def replace(src, dst, **kwargs):
                link(src, dst, **kwargs)
                if Path(dst).name == step:
                    path.write_bytes(b'changed at publication')

            original = path.read_bytes()
            with patch.object(os, 'link', side_effect=replace):
                self.assertEqual(self.stage()['code'], 'changed_during_check')
            path.write_bytes(original)

        for step, path in [(self.fx.name, self.proof), (origin.CATALOG, self.artifact)]:
            with self.subTest(step=step):
                fail_at(step, path)
                self.assertEqual(list(self.handoff.folder.iterdir()), [])

        self.store(self.package, self.artifact.read_bytes())
        stamp = check._stamp(self.package)
        fail_at(origin.CATALOG, self.index)
        self.assertEqual(list(self.handoff.folder.iterdir()), [self.package])
        self.assertEqual(check._stamp(self.package), stamp)
        self.assertTrue(self.stage()['ok'])
        self.assertEqual(check._stamp(self.package), stamp)

    def test_late_competing_copy_is_never_retracted(self):
        link = os.link

        def replace(src, dst, **kwargs):
            link(src, dst, **kwargs)
            if Path(dst).name == origin.CATALOG:
                other = self.fx.home / 'replacement'
                self.store(other, b'keep this instead')
                other.replace(self.package)

        with patch.object(os, 'link', side_effect=replace):
            self.assertFalse(self.stage()['ok'])
        self.assertEqual(self.package.read_bytes(), b'keep this instead')
        self.assertFalse(self.handoff.catalog.exists())
