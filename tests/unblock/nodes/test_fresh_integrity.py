# SPDX-License-Identifier: GPL-3.0-only
"""Offline invariants at the boundaries of the two publication jobs."""
import asyncio
import contextlib
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
from textwrap import dedent
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.unblock.nodes.test_fresh_readme import fresh_readme as readme
from tests.unblock.nodes.test_keep_fresh import FULL, WORKFLOW, keep, sign


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.root / 'snapshot'
        self.folder.mkdir()
        self.key = Ed25519PrivateKey.generate()
        self.enterContext(patch.object(sign.os, 'environ', {sign.ENV_KEY: self.key.private_bytes_raw().hex()}))
        self.enterContext(patch.object(sign.signed_list, 'KEYS', (self.key.public_key().public_bytes_raw().hex(),)))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def test_signed_snapshot_covers_the_web_inputs_and_groups(self):
        files = ['fresh.json', 'proxies.json', 'history.json', 'life.json', 'stability.json',
                 'servers/iphone.json', 'servers/iphone.en.json', 'servers/iphone.zh-CN.yaml',
                 'servers/iphone.srs', 'servers/iphone.mrs', 'proxies/telegram.json']
        for name in files:
            path = self.folder / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b'{}')
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        self.assertTrue(sign.verify_directory(self.folder, self.key.public_key())[0])
        for name in files:
            with self.subTest(name=name):
                path = self.folder / name
                path.write_bytes(b'[]')
                self.assertFalse(sign.verify_directory(self.folder, self.key.public_key())[0])
                path.write_bytes(b'{}')

    def test_directory_verification_never_follows_a_linked_parent(self):
        (self.folder / 'servers').mkdir()
        (self.folder / 'servers/DE.json').write_bytes(b'{}')
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        moved = self.root / 'moved'
        (self.folder / 'servers').rename(moved)
        (self.folder / 'servers').symlink_to(moved, target_is_directory=True)
        self.assertFalse(sign.verify_directory(self.folder, self.key.public_key())[0])

    def test_limits_apply_before_reading_signature_files(self):
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        sig = self.folder / 'manifest.sig'
        sig.write_bytes(sig.read_bytes() + b' ' * keep.opens.SIG_MAX_BYTES)
        self.assertFalse(sign.verify_directory(self.folder, self.key.public_key())[0])

    def test_signed_header_must_fit_the_next_renewals_reader(self):
        source = self.folder / 'fresh.txt'
        source.write_bytes(b'a' * keep.profiles.MAX_INPUT_BYTES)
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 1)
        self.assertFalse((self.folder / 'manifest.sig').exists())

    def test_a_bad_new_proxy_batch_cannot_replace_the_last_usable_one(self):
        previous = 'http://45.1.1.1:8080\n'
        (self.folder / 'proxies.txt').write_text(previous)
        (self.folder / 'fresh.json').write_text('{"proxies":{"published":1}}')
        new = self.root / 'new'
        new.mkdir()
        (new / 'proxies.json').write_text('{"published":2}')
        for i, bad in enumerate(('http://127.0.0.1:80', 'socks5://host.test:80', 'http://45.2.1.1:80?x=1')):
            with self.subTest(row=i):
                (new / 'proxies.txt').write_text(previous + bad + '\n')
                out = self.root / str(i)
                info = readme.build_branch_files(new, self.folder, out)
                self.assertFalse(info['proxies_updated'])
                self.assertEqual((out / 'proxies.txt').read_text(), previous)
                self.assertEqual((out / 'proxies/http.txt').read_text(), previous)
                self.assertEqual(json.loads((out / 'fresh.json').read_text())['proxies']['published'], 1)

    def test_bad_summary_does_not_replace_valid_input(self):
        path = self.folder / 'fresh.json'
        for text in ['{"published":1,"published":2}', '{"n":NaN}', '{"n":1e999}', r'{"n":"\ud800"}']:
            with self.subTest(text=text):
                path.write_text(text)
                self.assertIsNone(readme.fresh_proxies._read_json_dict(path))

    def test_telegram_sync_rejects_linked_input_and_output_folders(self):
        telegram = readme._load_sibling('fresh_telegram', 'fresh_telegram.py')
        now = readme.datetime.datetime.now(readme.datetime.UTC)
        telegram.write_lists(self.folder, [(telegram.Proxy('45.1.1.1', 80), 12, 10)], now.strftime('%Y-%m-%dT%H:%M:%SZ'))
        alias = self.root / 'linked'
        alias.symlink_to(self.folder, target_is_directory=True)
        out = self.root / 'out'
        out.mkdir()
        with self.subTest(case='source'):
            self.assertEqual(telegram.sync(alias, out, now), 0)
        linked_out = self.root / 'linked_out'
        linked_out.mkdir()
        (linked_out / 'proxies').symlink_to(out, target_is_directory=True)
        with self.subTest(case='target'):
            self.assertEqual(telegram.sync(self.folder, linked_out, now), 0)
            self.assertFalse((out / 'telegram.json').exists())

    def test_signing_rejects_an_oversized_list_and_an_unlisted_link(self):
        source = self.folder / 'fresh.txt'
        with source.open('wb') as stream:
            stream.truncate(keep.profiles.MAX_INPUT_BYTES + 1)
        with self.subTest(case='large'):
            self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 1)
        source.write_bytes(b'fixture')
        (self.folder / 'iphone.json').symlink_to(source)
        with self.subTest(case='link'):
            self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 1)
            self.assertFalse((self.folder / 'manifest.sig').exists())

    def test_full_renewal_accepts_legacy_metadata_but_requires_verified_lists(self):
        args = ['--prev-dir', str(self.folder), '--verify-previous']
        links = self.folder / 'fresh.txt'
        links.write_bytes(b'fixture')
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        metadata = self.folder / 'fresh.json'
        metadata.write_bytes(b'{}')
        self.assertEqual(keep.main(args), 0)
        with self.assertRaises(ValueError):
            keep.check_snapshot(self.folder)
        links.write_bytes(b'changed')
        self.assertEqual(keep.main(args), 1)
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        metadata.write_bytes(b'[]')
        self.assertEqual(keep.main(args), 1)

    def test_derived_lists_ignore_links_and_large_inputs(self):
        source = self.root / 'source'
        source.write_text('fixture')
        link = self.folder / 'fresh.txt'
        link.symlink_to(source)
        self.assertIsNone(readme.fresh_proxies._read_nonempty_text(link))
        with (self.folder / 'proxies.txt').open('wb') as stream:
            stream.write(b'http')
            stream.truncate(keep.quality.BRANCH_MAX_BYTES + 1)
        self.assertIsNone(readme.fresh_proxies._read_nonempty_text(self.folder / 'proxies.txt'))

    def test_summary_does_not_advertise_profiles_that_were_not_rebuilt(self):
        (self.folder / 'fresh.txt').write_text('# no usable nodes\n')
        (self.folder / 'fresh.json').write_text(json.dumps({
            'published': 1, 'checked_at': '2026-12-24T11:00:00Z',
            'iphone_profiles': {'sing_box': 1, 'countries': ['DE']},
        }))
        target = self.root / 'out'
        readme.build_branch_files(self.folder, None, target)
        self.assertFalse((target / 'iphone.json').exists())
        self.assertNotIn('iphone_profiles', json.loads((target / 'fresh.json').read_text()))

    def test_phone_node_cannot_shadow_the_fallback_group_or_supply_a_local_host(self):
        body = ('trojan://demo@45.10.1.1:443?sni=ok.example#Fallback\n'
                'trojan://demo@45.10.1.2:443?sni=internal.lan#Other\n')
        (self.folder / 'fresh.txt').write_text(body)
        (self.folder / 'servers').mkdir()
        (self.folder / 'servers/DE.txt').write_text(body)
        readme.fresh_iphone.build(self.folder)
        self.assertEqual((self.folder / 'fresh.txt').read_text(), body)
        for stem in ('iphone', 'servers/DE'):
            raw = (self.folder / (stem + '.yaml')).read_bytes()
            clash = json.loads(raw.removeprefix(keep.profiles.YAML_UPDATE_HEADER))
            names = {node['name'] for node in clash['proxies']}
            self.assertTrue(names.isdisjoint(group['name'] for group in clash['proxy-groups']))
            for group in clash['proxy-groups']:
                if group['type'] in ('url-test', 'fallback'):
                    self.assertEqual(set(group['proxies']), names)
            self.assertEqual([node['server'] for node in clash['proxies']], ['45.10.1.1'])
            config = json.loads((self.folder / (stem + '.json')).read_bytes())
            self.assertEqual(config['route']['final'], 'Open')
            self.assertEqual([o['server'] for o in config['outbounds'] if 'server' in o], ['45.10.1.1'])

    def test_rebuild_never_keeps_an_old_country_profile_when_only_one_format_fits(self):
        folder = self.folder / 'servers'
        folder.mkdir()
        (folder / 'DE.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        (folder / 'DE.json').write_bytes(b'old')
        with patch.object(keep.profiles, 'build_singbox_profile', side_effect=keep.servers.UnblockError('nothing_supported')):
            readme.fresh_iphone.build(self.folder)
        self.assertTrue((folder / 'DE.yaml').is_file())
        self.assertFalse((folder / 'DE.json').exists())

    def test_branch_output_cannot_be_linked(self):
        (self.folder / 'fresh.txt').write_text('# no nodes\n')
        (self.folder / 'fresh.json').write_text('{"published":0}')
        target = self.root / 'out'
        target.mkdir()
        (target / 'servers').symlink_to(self.folder, target_is_directory=True)
        with self.assertRaises(ValueError):
            readme.build_branch_files(self.folder, None, target)
        self.assertFalse((self.folder / 'badge.svg').exists())


class Inputs(unittest.TestCase):
    def test_collection_cancellation_closes_the_database(self):
        from proxy_workbench.proxies.checks import engine

        with patch.object(engine, 'open_db') as opened, patch.object(engine, 'collect', side_effect=asyncio.CancelledError):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(readme.fresh_proxies.collect_upstream_proxies(sources=[{}]))
            opened.return_value.close.assert_called_once()

    def test_proxy_port_is_bounded_ascii_decimal(self):
        for port in ['²', '３', '1' * 5000]:
            with self.subTest(length=len(port)):
                self.assertIsNone(readme.fresh_proxies.parse_global_proxy('45.10.1.1:' + port))

    def test_engine_answer_belongs_to_the_requested_address(self):
        proxy = readme.fresh_proxies
        candidate = proxy.ProxyCandidate('45.10.1.1:80', '45.10.1.1', 80)
        row = dict(kind='http', at=0, delay=1, country='DE', address='45.10.1.2:80')
        self.assertEqual(proxy._parse_proxy_rows(json.dumps([row]), [candidate]), ([], 0))

    def test_proxy_engine_cannot_count_a_forgery_or_a_repeated_result(self):
        proxy = readme.fresh_proxies
        candidate = proxy.ProxyCandidate('45.10.1.1:80', '45.10.1.1', 80)
        row = dict(kind='http', at=0, delay=1, country='DE')
        for invalid in [dict(forged=True), dict(exit='127.0.0.1'), dict(exit=[])]:
            with self.subTest(field=invalid):
                self.assertEqual(proxy._parse_proxy_rows(json.dumps([{**row, **invalid}]), [candidate]), ([], 0))
        self.assertEqual(proxy._parse_proxy_rows(json.dumps([row, row]), [candidate]),
                         proxy._parse_proxy_rows(json.dumps([row]), [candidate]))

    def test_oversized_numeric_marks_are_not_converted(self):
        for value in ['9' * 4500 + ' ms', ' · ' + '9' * 4500 + ' h', ' · ' + '9' * 400 + ' Mbps']:
            with self.subTest(unit=value[-2:]):
                self.assertEqual(readme.parse_server_marks('trojan://a@host.test:443#name ' + value),
                                 (None, None, 0, 0))


def script(flow, name):
    block = flow.split('      - name: ' + name + '\n', 1)[1].split('        run: |\n', 1)[1]
    return dedent(re.split(r'\n(?= {0,9}\S)', block, maxsplit=1)[0])


class Publication(unittest.TestCase):
    def test_short_retry_checks_every_signed_root_file(self):
        apply = script(WORKFLOW, 'Apply the signed updates to a single parentless snapshot')
        with tempfile.TemporaryDirectory() as tmp:
            updates = Path(tmp) / 'updates'
            updates.mkdir()
            for name in ('reliable.txt', 'iphone.json', 'iphone.yaml', 'manifest.txt', 'manifest.sig'):
                (updates / name).write_bytes(b'fixture')
            stubs = """
date() { echo 2000; }
timeout() { shift; "$@"; }
gh() { echo false; }
git() {
  case "$1" in
    init|config|cat-file|fetch) ;;
    rev-parse) echo newer ;;
    diff) [[ " $* " != *" $CHANGED "* ]] ;;
    *) echo unexpected; return 42 ;;
  esac
}
"""
            for name in sign._ROOT_FILES:
                with self.subTest(name=name):
                    result = subprocess.run(['/bin/bash', '-e', '-c', stubs + apply], cwd=tmp,
                                            env=dict(PATH='', CHANGED=name, RUNNER_TEMP=tmp, BASE='a' * 40,
                                                     STARTED='2000', GITHUB_REPOSITORY='org/project'),
                                            capture_output=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(b'superseded', result.stdout)

    def test_new_branch_appearing_mid_run_is_not_merged_as_verified(self):
        prepare = script(FULL, 'Prepare branch snapshot')
        with tempfile.TemporaryDirectory() as tmp:
            stubs = """
git() { return 0; }
env() { echo called; exit 0; }
"""
            result = subprocess.run(['/bin/bash', '-e', '-c', stubs + prepare], cwd=tmp,
                                    env={'RUNNER_TEMP': tmp, 'GITHUB_REPOSITORY': 'org/project',
                                         'PREVIOUS': 'absent', 'PATH': '/bin:/usr/bin'},
                                    capture_output=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b'called', result.stdout)
        self.assertIn('echo "base=absent"', script(FULL, 'Check survival of previous list'))

    def test_full_publication_requires_default_branch_signature_and_lease(self):
        before, after = FULL.split('\n  publish:\n', 1)
        self.assertIn("github.ref == format('refs/heads/{0}', github.event.repository.default_branch)", before)
        self.assertIn('test -s "$RUNNER_TEMP/publish/manifest.sig"', before)
        self.assertIn('git push --force-with-lease="refs/heads/servers:$BASE"', after)
        self.assertIn('BASE: ${{ needs.collect.outputs.base }}', after)
        self.assertLess(before.index('--verify-previous'), before.index('packaging/fresh_history.py'))
        self.assertIn('PREVIOUS: ${{ steps.previous.outputs.base }}', before)
        self.assertNotIn('git push --force ', after)

    def test_only_the_archive_sealed_by_the_collecting_job_is_unpacked(self):
        for flow, source, dest, job in [(FULL, 'publish', 'publish-servers', 'collect'),
                                         (WORKFLOW, 'updates', 'updates', 'check')]:
            with self.subTest(job=job), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                before, after = flow.split('\n  publish:\n', 1)
                self.assertIn('id: upload', before)
                self.assertIn('artifact-ids: ${{ needs.' + job + '.outputs.artifact }}', after)
                self.assertIn('EXPECTED: ${{ needs.' + job + '.outputs.digest }}', after)
                seal = script(before, 'Seal publication files')
                verify = script(after, 'Check publication files')
                (folder / source).mkdir()
                (folder / source / 'manifest.sig').write_bytes(b'fixture')
                (folder / source / 'iphone.json').write_bytes(b'{}')
                env = {'RUNNER_TEMP': tmp, 'GITHUB_OUTPUT': str(folder / 'output'),
                       'PATH': '/bin:/usr/bin:/sbin:/usr/sbin'}
                def run(cmd):
                    return subprocess.run(['/bin/bash', '-e', '-c', cmd], env=env, cwd=folder,
                                          capture_output=True, timeout=10)
                result = run(seal)
                self.assertEqual(result.returncode, 0, result.stderr)
                env['EXPECTED'] = (folder / 'output').read_text().strip().split('=')[1]
                (folder / source).rename(folder / 'original')
                (folder / 'download').mkdir()
                archive = (folder / 'snapshot.tar').rename(folder / 'download/snapshot.tar')
                data = archive.read_bytes()
                archive.write_bytes(data.replace(b'{}', b'[]'))
                self.assertNotEqual(run(verify).returncode, 0)
                self.assertFalse((folder / dest / 'iphone.json').exists())
                archive.write_bytes(data)
                result = run(verify)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((folder / dest / 'iphone.json').read_bytes(), b'{}')
