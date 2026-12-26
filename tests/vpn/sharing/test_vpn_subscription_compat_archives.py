"""Whole-file subscriptions check, independent of the executable-only bundle verifier."""
from contextlib import redirect_stdout
from dataclasses import replace
import hashlib
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench.delivery import offline_kit
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.sharing import compat
from proxy_workbench.__main__ import main
from proxy_workbench.vpn.clients.sing_box_pins import SING, SING_VERSION
from tests.vpn.clients import test_clients236
from tests.vpn.sharing import test_compat235


RAW = b'PK\x03\x04private-fake-archive'
CHANGED = RAW[:-1] + b'!'
DIGEST = hashlib.sha256(RAW).hexdigest()
PIN = replace(SING['linux-arm64'], archive_size=len(RAW), archive_sha256=DIGEST)


class ClientArchives(unittest.TestCase):
    def fixture(self, case):
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case

    def test_only_current_catalog_with_separate_unambiguous_file_kinds(self):
        releases = compat.client_releases()
        pins = [*offline_kit._kit_pins().values(), *SING.values()]
        self.assertEqual(len(releases), len(pins) * 2)
        for pin in pins:
            binary = releases[pin.sha256]
            self.assertEqual(binary['file_kind'], 'binary')
            self.assertEqual(releases[pin.archive_sha256], dict(binary, file_kind='archive', size=pin.archive_size))
        for duplicate in (PIN.sha256, SING['darwin-arm64'].archive_sha256):
            with patch.dict(SING, {'linux-arm64': replace(PIN, archive_sha256=duplicate)}):
                with self.assertRaises(compat.VpnError):
                    compat.client_releases()

    def test_only_the_separate_section_adds_baseline_releases(self):
        manifest = dist._manifest()
        variants = manifest.pop('compatible')
        # Legacy manifests expose the original catalog, even with unexpected extra target names.
        manifest['targets'].update(variants)
        with patch.object(dist, '_manifest', return_value=manifest):
            releases = compat.client_releases()
            self.assertEqual(len(releases), (len(offline_kit.PLATFORMS) + len(SING)) * 2)
            for pin in variants.values():
                self.assertNotIn(pin['sha256'], releases)
                self.assertNotIn(pin['archive_sha256'], releases)
            manifest['compatible'] = {'linux-amd64-compatible': variants['linux-amd64-compatible']}
            with self.assertRaisesRegex(compat.VpnError, 'invalid_manifest'):
                compat.client_releases()

    def test_desktop_distinguishes_standard_and_baseline_without_changing_the_floor(self):
        case = self.fixture(test_clients236.ClientVersions())
        for target in dist.COMPATIBLE_TARGETS:
            for platform in (target, target.removesuffix('-compatible')):
                pin = next(iter(dist._pins(platform).values()))
                for kind, proposal in [('archive', dict(observed_archive_sha256=pin.archive_sha256)),
                                       ('binary', dict(observed_sha256=pin.sha256))]:
                    with self.subTest(platform=platform, kind=kind):
                        clients = case.request['clients'].copy()
                        clients[1] = proposal
                        report = case.owner(dict(case.request, clients=clients))
                        self.assertEqual(report['code'], 'versions_match')
                        self.assertFalse(report['import_verified'])
                        row = report['devices'][1]
                        self.assertEqual((row['proposed_platform'], row['proposed_file_kind']), (platform, kind))
                        self.assertEqual((row['proposed_version'], row['minimum_version']),
                                         (pin.version.lstrip('v'), '1.19.35'))

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_MIHOMO_COMPATIBLE_DIR'), 'local baseline archives')
    def test_cli_identifies_all_three_verified_archives_and_unpacked_files_without_launch(self):
        case = self.fixture(test_compat235.SubscriptionCompatibility())
        item = case.add('clash')
        case.snapshot()
        source = Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_COMPATIBLE_DIR'])
        archive, binary = case.home / 'unknown-1', case.home / 'unknown-2'
        for path in (archive, binary):
            path.touch(mode=0o600)
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError))
        for target in dist.COMPATIBLE_TARGETS:
            pin = next(iter(dist._pins(target).values()))
            with dist._local_archive(source / pin.archive, pin) as verified, binary.open('wb') as output:
                archive.write_bytes(verified.getbuffer())
                dist._unpack(verified, pin, output)
            for path, kind in [(archive, 'archive'), (binary, 'binary')]:
                with self.subTest(target=target, kind=kind), patch.object(dist, '_unpack', side_effect=AssertionError):
                    args = ['--client-file', item.grant_id, str(path)]
                    out = io.StringIO()
                    with redirect_stdout(out):
                        self.assertEqual(main(['vpn-compat', *case.base, *args]), 0)
                    report = json.loads(out.getvalue())
                    self.assertFalse(report['import_verified'])
                    row, = report['devices']
                    self.assertEqual((row['proposed_platform'], row['proposed_file_kind']), (target, kind))
                    self.assertEqual((row['proposed_program'], row['proposed_version']),
                                     ('mihomo', pin.version.lstrip('v')))
                    with path.open('r+b') as changed:
                        first = changed.read(1)[0]
                        changed.seek(0)
                        changed.write(bytes([first ^ 1]))
                    self.assertEqual(case.cli(*args), dict(ok=False, code='invalid_client_file'))

    def test_cli_uses_only_exact_bytes_and_length_regardless_of_name(self):
        case = self.fixture(test_compat235.SubscriptionCompatibility())
        item = case.add('sing-box')
        case.snapshot()
        chosen = case.home / 'secret-other-client.exe'
        args = ['--client-file', item.grant_id, str(chosen)]
        chosen.write_bytes(RAW)
        with patch('zipfile.ZipFile', side_effect=AssertionError), patch('gzip.GzipFile', side_effect=AssertionError), \
                patch.dict(SING, {'linux-arm64': PIN}):
            output = io.StringIO()
            with redirect_stdout(output), patch('subprocess.Popen', side_effect=AssertionError):
                self.assertEqual(main(['vpn-compat', *case.base, *args]), 0)
            self.assertNotIn(chosen.name, output.getvalue())
            report = json.loads(output.getvalue())
            row = report['devices'][0]
            self.assertEqual((row['proposed_file_kind'], row['proposed_program'], row['proposed_version'],
                              row['proposed_platform']), ('archive', 'sing-box', SING_VERSION, 'linux-arm64'))
            self.assertNotIn(DIGEST, json.dumps(report))
            self.assertFalse(report['import_verified'])
            with patch.dict(SING, {'linux-arm64': replace(PIN, archive_size=len(RAW) + 1)}):
                self.assertEqual(case.cli(*args)['code'], 'invalid_client_file')
            for content in (CHANGED, RAW[:-1], RAW + b'!', b'\x1f\x8bprivate'):
                chosen.write_bytes(content)
                self.assertEqual(case.cli(*args), dict(ok=False, code='invalid_client_file'))

    def test_desktop_catalog_and_comparison_bind_to_owner_list(self):
        case = self.fixture(test_clients236.ClientVersions())
        binding = {key: case.request[key] for key in ('delivery_revision', 'requirements_revision')}
        query = dict(action='subscription-compat-releases', **binding)
        self.assertEqual(case.http.post(test_clients236.URL, json=query, headers={'X-Workbench-Token': ''})
                         .status_code, 403)
        self.assertEqual(case.owner(query)['releases'], compat.client_releases())
        case.owner(dict(query, filename='private'), 400)
        pin = SING['linux-arm64']
        proposal = dict(observed_archive_sha256=pin.archive_sha256)
        request = dict(case.request, clients=[proposal, proposal, dict(observed_sha256=pin.sha256)])
        result = case.owner(request)
        self.assertEqual([x['proposed_file_kind'] for x in result['devices']], ['archive', 'archive', 'binary'])
        self.assertEqual([x['reasons'] for x in result['devices']], [[], ['wrong_program'], []])
        self.assertNotIn(pin.archive_sha256, json.dumps(result))
        for invalid in (dict(observed_archive_sha256=pin.sha256), dict(observed_archive_sha256='0' * 64),
                        dict(proposal, observed_sha256=pin.sha256), dict(proposal, size=pin.archive_size)):
            response = case.owner(dict(request, clients=[invalid, None, None]), 400)
            self.assertEqual(response['code'], 'invalid_client')
        case.store.revoke(case.rows[0]['id'])
        case.owner(query, 409)
        case.owner(request, 409)

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome')
    def test_browser_only_submits_known_archive_digest_after_size_check(self):
        from playwright.sync_api import expect

        case = self.fixture(test_clients236.ClientVersions())
        self.enterContext(patch.dict(SING, {'linux-arm64': PIN}))
        page, group, _, requests = case.open_comparison()
        posts = []
        page.on('request', lambda q: posts.append(q.post_data) if q.method == 'POST' else None)
        files = group.locator('input[type=file]')
        files.first.set_input_files(dict(name='server.json', mimeType='application/json',
                                         buffer=test_clients236.SERVER.encode()))
        for i in (1, 2):
            group.get_by_role('textbox').nth(i).fill(case.request['clients'][i]['version'])
        check = group.get_by_role('button', name='Check all versions')
        chosen = dict(name='private-mihomo.zip', mimeType='application/zip', buffer=RAW)
        files.nth(1).set_input_files(chosen)
        with patch.dict(SING, {'linux-arm64': replace(PIN, archive_size=len(RAW) + 1)}):
            check.click()
            expect(group).to_contain_text('Unknown release or invalid size')
        self.assertFalse(any(q['action'] == 'subscription-compat' for q in requests))
        check.click()
        expect(group).to_contain_text('All versions match')
        expect(group).to_contain_text('Official archive · Release identified by SHA-256 · sing-box · ' +
                                      SING_VERSION + ' · linux-arm64')
        files.nth(1).set_input_files(dict(chosen, buffer=CHANGED))
        check.click()
        expect(group).to_contain_text('Unknown release or invalid size')
        expect(group).not_to_contain_text('All versions match')
        submitted = [q for q in requests if q['action'] == 'subscription-compat']
        self.assertEqual(submitted, [dict(case.request, clients=[dict(observed_archive_sha256=DIGEST),
                                                                 *case.request['clients'][1:]])])
        for marker in ('private-mihomo', 'private-fake', hashlib.sha256(CHANGED).hexdigest()):
            self.assertNotIn(marker, json.dumps(posts))
