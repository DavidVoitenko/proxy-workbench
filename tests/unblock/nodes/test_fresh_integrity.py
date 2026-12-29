# SPDX-License-Identifier: GPL-3.0-only
"""Offline invariants at the boundaries of the two publication jobs."""
import asyncio
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
from textwrap import dedent
import unittest
from unittest.mock import Mock, patch
from urllib.parse import quote
import zlib

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.unblock.nodes.test_fresh_readme import fresh_readme as readme
from tests.unblock.nodes.test_keep_fresh import FULL, WORKFLOW, keep, sign
from tests.support.unix_text import setUpModule  # noqa: F401  unittest calls it

PATH = os.environ.get('PATH', os.defpath)      # setUp hides the real environment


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

    def test_unsigned_git_controls_cannot_enter_the_base_of_a_short_renewal(self):
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        for name in ('.gitattributes', '.gitmodules', '.gitignore'):
            with self.subTest(name=name):
                item = self.folder / name
                item.write_text('*.txt text eol=crlf\n')
                self.assertFalse(sign.verify_directory(self.folder, self.key.public_key())[0])
                item.unlink()

    def test_full_verifier_rechecks_options_after_screening(self):
        source = self.folder / 'fresh.txt'
        base = 'trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
        for extra in ('sni=other.example&', 'unknown=1&', '%73ni=ok.example&'):
            with self.subTest(extra=extra):
                source.write_text(base.replace('?', '?' + extra))
                self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
                self.assertEqual(keep.main(['--prev-dir', str(self.folder), '--verify-publication']), 1)

    def test_publication_requires_the_same_endpoint_syntax_as_the_exporter(self):
        source = self.folder / 'fresh.txt'
        original = 'trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
        for extra in ('/ignored', '/@45.10.1.2:443', '/profile.json'):
            with self.subTest(path=extra):
                source.write_text(original.replace('?', extra + '?'))
                self.assertIsNone(readme.fresh_proxies._read_server_list(source, publication=True))
        source.write_text(original)
        self.assertEqual(readme.fresh_proxies._read_server_list(source, publication=True), original)

    def test_publication_checks_web_counts_against_the_actual_lists(self):
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#🇩🇪%2080%20ms\n')
        (self.folder / 'fresh.json').write_text('{"published":1,"countries":{"DE":1}}')
        (self.folder / 'proxies.txt').write_text('http://45.1.1.1:80\n')
        (self.folder / 'proxies.json').write_text('{"published":1,"kinds":{"http":1,"socks5":0}}')
        target = self.root / 'out'
        readme.build_branch_files(self.folder, None, target)
        def verify():
            self.assertEqual(sign.main(['sign', '--dir', str(target)]), 0)
            return keep.main(['--prev-dir', str(target), '--verify-publication'])
        self.assertEqual(verify(), 0)
        for name, field, value in [
                ('fresh.json', 'published', 2), ('fresh.json', 'published', True),
                ('fresh.json', 'countries', {'DE': True}), ('fresh.json', 'countries', {'NL': 1}),
                ('fresh.json', 'iphone_profiles.sing_box', True), ('fresh.json', 'proxies.published', 2),
                ('proxies.json', 'kinds', {'http': 0, 'socks5': 1})]:
            with self.subTest(name=name, field=field, value=value):
                path = target / name
                original = path.read_bytes()
                data = json.loads(original)
                section, _, key = field.rpartition('.')
                (data[section] if section else data)[key] = value
                path.write_text(json.dumps(data))
                try:
                    self.assertEqual(verify(), 1)
                finally:
                    path.write_bytes(original)

    def test_cleaning_a_retained_proxy_list_does_not_block_the_server_renewal(self):
        previous = self.root / 'previous'
        previous.mkdir()
        (previous / 'proxies.txt').write_text('http://45.1.1.1:80\nsocks5://45.2.2.2:1080\n')
        old = {'checked_at': '2026-01-01T10:00:00Z', 'published': 2,
               'kinds': {'http': 1, 'socks5': 1}, 'countries': {'DE': 1, 'PT': 1}}
        (previous / 'fresh.json').write_text(json.dumps({'proxies': old}))
        excluded = hashlib.sha256(b'45.1.1.1/32').hexdigest()
        self.assertEqual(keep.servers.left_out.clean(previous, frozenset([excluded])), 1)
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        (self.folder / 'fresh.json').write_text('{"published":1}')
        target = self.root / 'out'
        info = readme.build_branch_files(self.folder, previous, target)
        self.assertTrue(info['servers_updated'])
        self.assertFalse(info['proxies_updated'])
        self.assertEqual(sign.main(['sign', '--dir', str(target)]), 0)
        self.assertEqual(keep.main(['--prev-dir', str(target), '--verify-publication']), 0)
        stats = json.loads((target / 'proxies.json').read_text())
        self.assertEqual(stats, json.loads((target / 'fresh.json').read_text())['proxies'])
        self.assertEqual(stats['published'], 1)
        self.assertEqual(stats['checked_at'], old['checked_at'])
        self.assertEqual(stats['kinds'], {'http': 0, 'socks5': 1})
        self.assertFalse(stats.get('countries'))
        self.assertEqual((target / 'proxies.txt').read_text(), 'socks5://45.2.2.2:1080\n')

    def test_limits_apply_before_reading_signature_files(self):
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        sig = self.folder / 'manifest.sig'
        sig.write_bytes(sig.read_bytes() + b' ' * keep.opens.SIG_MAX_BYTES)
        self.assertFalse(sign.verify_directory(self.folder, self.key.public_key())[0])

    def test_verifier_also_checks_the_inline_proof_clients_use_on_mirrors(self):
        source = self.folder / 'fresh.txt'
        source.write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        original = source.read_bytes()
        body = original.partition(b'\n')[2]
        # A valid outer manifest alone cannot establish that the embedded proof works.
        for bad in [body[len(sign.RENEW):], original.replace(b'fresh.txt', b'other.txt'),
                    original.replace(b'45.10.1.1', b'45.10.1.2')]:
            with self.subTest(length=len(bad)):
                source.write_bytes(bad)
                manifest = sign.build_manifest(self.folder)
                (self.folder / 'manifest.txt').write_bytes(manifest)
                (self.folder / 'manifest.sig').write_text(sign.sign_bytes(self.key, manifest))
                self.assertEqual(keep.main(['--prev-dir', str(self.folder), '--verify-publication']), 1)

    def test_invalid_calendar_date_is_rejected_before_changing_a_list(self):
        source = self.folder / 'fresh.txt'
        original = b'fixture\n'
        source.write_bytes(original)
        for stamp in ('2026-02-31T12:00:00Z', '2026-12-01T25:00:00Z', 'bad'):
            with self.subTest(stamp=stamp):
                self.assertEqual(sign.main(['sign', '--dir', str(self.folder), '--time', stamp]), 1)
                self.assertEqual(source.read_bytes(), original)
                with self.assertRaises(ValueError):
                    sign.parse_manifest(f'version 1\ntime {stamp}\n'.encode())

    def test_publication_rejects_bad_web_dates_and_future_or_stale_manifests(self):
        source = self.folder / 'fresh.txt'
        source.write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        summary = self.folder / 'fresh.json'
        args = ['--prev-dir', str(self.folder), '--verify-publication']
        for stamp in ('2025-01-03T08:15:00Z', '2025-02-31T12:00:00Z', '2099-01-01T00:00:00Z', [], True):
            with self.subTest(stamp=stamp):
                summary.write_text(json.dumps({'published': 1, 'checked_at': stamp}))
                self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
                self.assertEqual(keep.main(args), int(stamp != '2025-01-03T08:15:00Z'))
        summary.write_text('{"published":1}')
        for stamp in ('2020-01-01T00:00:00Z', '2099-01-01T00:00:00Z'):
            with self.subTest(manifest=stamp):
                self.assertEqual(sign.main(['sign', '--dir', str(self.folder), '--time', stamp]), 0)
                self.assertEqual(keep.main(['--prev-dir', str(self.folder), '--verify-previous']), 0)
                self.assertEqual(keep.main(args), 1)

    def test_untracked_root_lists_cannot_survive_a_short_refresh(self):
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        for name in ('backup.txt', 'iphone.old.json', 'iphone.yml'):
            with self.subTest(name=name):
                path = self.folder / name
                path.write_bytes(b'fixture')
                self.assertFalse(sign.verify_directory(self.folder, self.key.public_key())[0])
                path.unlink()

    def test_signed_header_must_fit_the_next_renewals_reader(self):
        source = self.folder / 'fresh.txt'
        source.write_bytes(b'a' * keep.profiles.MAX_INPUT_BYTES)
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 1)
        self.assertFalse((self.folder / 'manifest.sig').exists())

    def test_publication_folders_cannot_smuggle_unsigned_or_linked_files(self):
        source = self.root / 'outside'
        source.write_text('fixture')
        for name in ('servers/other.json', 'proxies/other.js', 'servers/DE.json'):
            with self.subTest(name=name):
                target = self.folder / name
                target.parent.mkdir(exist_ok=True)
                if name.endswith('DE.json'):
                    target.hardlink_to(source)
                else:
                    target.write_text('fixture')
                self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 1)
                self.assertFalse((self.folder / 'manifest.sig').exists())
                target.unlink()

    def test_foreign_subscription_cannot_enter_full_short_or_country_lists(self):
        previous = 'trojan://demo@45.10.1.1:443?sni=ok.example#🇩🇪%2080%20ms\n'
        other = 'https://other.invalid/list#🇩🇪%201%20ms\n'
        (self.folder / 'fresh.txt').write_text(previous)
        (self.folder / 'fresh.json').write_text('{"published":1}')
        new = self.root / 'new'
        (new / 'servers').mkdir(parents=True)
        (new / 'fresh.json').write_text('{"published":2}')
        (new / 'fresh.txt').write_text(previous + other)
        (new / 'servers/DE.txt').write_text(other)
        (new / 'reliable.txt').write_text(other)
        for stage in ('full', 'derived'):
            with self.subTest(stage=stage):
                out = self.root / stage
                info = readme.build_branch_files(new, self.folder, out)
                self.assertEqual(info['servers_updated'], stage == 'derived')
                self.assertEqual((out / 'fresh.txt').read_text(), previous)
                self.assertEqual((out / 'servers/DE.txt').read_text(), previous)
                self.assertFalse((out / 'reliable.txt').exists())
            (new / 'fresh.txt').write_text(previous)

    def test_only_advertise_formats_that_were_built_for_a_country(self):
        body = ('vless://00000000-0000-4000-8000-000000000001@45.10.1.1:443?security=tls&sni=ok.example'
                '&type=xhttp#🇩🇪%2050%20ms\n'
                'trojan://demo@45.10.1.2:443?sni=ok.example#🇵🇹%2080%20ms\n')
        (self.folder / 'fresh.txt').write_text(body)
        (self.folder / 'fresh.json').write_text('{"published":2,"countries":{"DE":1,"PT":1}}')
        self.assertEqual(readme.fresh_iphone.screen_lists(self.folder), 2)
        target = self.root / 'out'
        readme.build_branch_files(self.folder, None, target)
        path = target / 'fresh.json'
        doc = json.loads(path.read_text())
        profiles = doc['iphone_profiles']
        self.assertFalse((target / 'servers/DE.json').exists())
        self.assertTrue((target / 'servers/DE.yaml').is_file())
        self.assertEqual(profiles['countries'], ['DE', 'PT'])
        self.assertEqual(profiles.get('by_format'), {'json': ['PT'], 'yaml': ['DE', 'PT']})
        args = ['--prev-dir', str(target), '--verify-publication']
        self.assertEqual(sign.main(['sign', '--dir', str(target)]), 0)
        self.assertEqual(keep.main(args), 0)
        profiles['by_format']['json'].append('DE')
        path.write_text(json.dumps(doc))
        self.assertEqual(sign.main(['sign', '--dir', str(target)]), 0)
        self.assertEqual(keep.main(args), 1)

    def test_removed_country_is_not_advertised_in_the_final_summary(self):
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#🇩🇪%2080%20ms\n')
        (self.folder / 'fresh.json').write_text('{"published":1,"countries":{"DE":1}}')
        target = self.root / 'out'
        enforce = readme.fresh_quality.enforce_branch_budget
        def trim(directory):
            self.assertTrue((directory / 'servers/DE.json').is_file())
            return enforce(directory, max_bytes=readme.fresh_quality.branch_size_bytes(directory) - 1)
        with patch.object(readme.fresh_quality, 'enforce_branch_budget', side_effect=trim):
            info = readme.build_branch_files(self.folder, None, target)
        self.assertFalse((target / 'servers/DE.json').exists())
        self.assertTrue((target / 'iphone.json').is_file())
        self.assertEqual(json.loads((target / 'fresh.json').read_text())['iphone_profiles']['countries'], [])
        self.assertEqual(info['iphone_profiles']['countries'], [])
        self.assertEqual(info['branch_bytes'], readme.fresh_quality.branch_size_bytes(target))

    def test_raw_lists_recheck_secondary_hosts_before_publication(self):
        source = self.folder / 'fresh.txt'
        realm = 'hysteria2+realm://dummy@r.example/my-cabin?auth=p&sni=s.example&stun='
        valid = realm + 's1.example:3478#demo\n'
        source.write_text(valid)
        self.assertEqual(readme.fresh_proxies._read_server_list(source), valid)
        for line in [realm + '127.0.0.1:3478', realm + 'printer.lan:3478',
                     'trojan://demo@10.0.0.1:443?sni=ok.example']:
            with self.subTest(line=line):
                source.write_text(valid + line + '\n')
                self.assertIsNone(readme.fresh_proxies._read_server_list(source))

    def test_summary_cannot_expand_past_the_reader_limit_when_indented(self):
        path = self.folder / 'fresh.json'
        path.write_text('{"published":1,"x":' + '[' * 40 + '0,' * 4096 + '0' + ']' * 40 + '}')
        self.assertIsNone(readme.fresh_proxies._read_json_dict(path))

    def test_signed_summary_must_fit_the_page_and_worker_readers(self):
        (self.folder / 'fresh.json').write_text(json.dumps({'extra': 'a' * 262144}))
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 1)
        self.assertFalse((self.folder / 'manifest.sig').exists())

    def test_corrupt_optional_history_cannot_stop_a_new_list(self):
        new = self.root / 'new'
        new.mkdir()
        (new / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        (new / 'fresh.json').write_text('{"published":1,"checked_at":"2026-01-01T10:00:00Z"}')
        history = self.folder / 'history.json'
        life = new / 'life.json'
        for i, path in enumerate([history, life]):
            with self.subTest(file=path.name):
                history.write_text('{}')
                path.write_text('[' * 2000 + ']' * 2000)
                out = self.root / f'out{i}'
                self.assertTrue(readme.build_branch_files(new, self.folder, out)['servers_updated'])
                self.assertEqual(json.loads((out / 'fresh.json').read_text())['published'], 1)

    def test_bad_timezone_cannot_abort_a_renewal(self):
        new = self.root / 'new'
        new.mkdir()
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        (self.folder / 'fresh.json').write_text('{"published":1,"checked_at":"2026-01-01T10:00:00Z"}')
        (new / 'fresh.txt').write_text('trojan://demo@45.10.1.2:443?sni=ok.example#DE\n')
        (new / 'fresh.json').write_text('{"published":1,"checked_at":"0001-01-01T00:00:00+03:00"}')
        out = self.root / 'out'
        self.assertFalse(readme.build_branch_files(new, self.folder, out)['servers_updated'])
        self.assertEqual((out / 'fresh.txt').read_bytes(), (self.folder / 'fresh.txt').read_bytes())

    def test_damaged_optional_opens_cannot_stop_a_proxy_renewal(self):
        new = self.root / 'new'
        new.mkdir()
        (new / 'proxies.txt').write_text('http://45.1.1.1:8080\n')
        (new / 'proxies.json').write_text('{"published":1,"checked_at":"2026-01-01T10:00:00Z"}')
        bad_name = {'schema': 1, 'checked_at': '2026-01-01T10:00:00Z',
                    'services': [{'id': 'site', 'name': '\ud800'}],
                    'countries': {'DE': {'site': {'asked': 1, 'opened': 1, 'refused': 0}}}}
        for folder in (self.folder, new):
            for i, doc in enumerate([{'schema': 1, 'checked_at': '0001-01-01T00:00:00+03:00'}, bad_name]):
                with self.subTest(folder=folder.name, case=i):
                    path = folder / 'opens.json'
                    path.write_text(json.dumps(doc))
                    out = self.root / f'out-{folder.name}-{i}'
                    try:
                        result = readme.build_branch_files(new, self.folder, out)
                        self.assertTrue(result['proxies_updated'])
                        self.assertFalse(result['has_opens'])
                    finally:
                        path.unlink()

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

    def test_check_new_publication_against_client_keys_and_parse_every_node(self):
        check = 'python packaging/keep_fresh.py --prev-dir "$RUNNER_TEMP/publish" --verify-publication'
        self.assertIn(check, FULL)
        self.assertLess(FULL.index('packaging/fresh_sign.py sign'), FULL.index(check))
        self.assertLess(FULL.index(check), FULL.index('tar -cf snapshot.tar'))
        args = ['--prev-dir', str(self.folder), '--verify-publication']
        good = 'trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
        (self.folder / 'fresh.txt').write_text(good)
        (self.folder / 'servers').mkdir()
        country = self.folder / 'servers/DE.txt'
        for line in (good, 'trojan://bad\n', 'trojan://demo@10.0.0.1:443#DE\n'):
            country.write_text(line)
            self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
            self.assertEqual(keep.main(args), 0 if line == good else 1)
        country.write_text(good)
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        other = Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
        with patch.object(keep.signed_list, 'KEYS', (other,)):
            self.assertEqual(keep.main(args), 1)

    def test_published_lists_reject_extra_directives_and_local_transport_names(self):
        args = ['--prev-dir', str(self.folder), '--verify-publication']
        good = 'trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
        for body in ('\n#profile-update-interval: 1\n' + good, good.replace('ok.example', 'internal.lan'),
                     good.replace('#DE', '&type=ws&host=localhost#DE'), '\n'):
            with self.subTest(body=body):
                (self.folder / 'fresh.txt').write_text(body)
                self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
                self.assertEqual(keep.main(args), 1)

    def test_port_or_numeric_alias_does_not_hide_a_local_transport_host(self):
        source = self.folder / 'fresh.txt'
        prefix = 'trojan://demo@45.10.1.1:443?sni=ok.example&type=ws&host='
        for host in ('localhost:443', 'printer.lan:8443', '127.0.0.1:80', '[::1]:443', '127.1', '0x7f000001'):
            with self.subTest(host=host):
                source.write_text(prefix + host + '#DE\n')
                self.assertIsNone(readme.fresh_proxies._read_server_list(source, publication=True))
                self.assertEqual(readme.fresh_iphone._profile_input(source), '')
        source.write_text(prefix + 'cdn.example:8443#DE\n')
        self.assertTrue(readme.fresh_proxies._read_server_list(source, publication=True))
        self.assertTrue(readme.fresh_iphone._profile_input(source))
        # A non-address SNI is a TLS label, not a second destination.
        source.write_text('trojan://demo@45.10.1.1:443?sni=relay#DE\n')
        self.assertTrue(readme.fresh_proxies._read_server_list(source, publication=True))

    def test_shortened_country_list_keeps_a_verifiable_profile(self):
        nodes = ''.join(f'trojan://demo@45.10.1.{i}:443?sni=ok.example#🇩🇪%20{i}%20ms\n' for i in range(1, 25))
        (self.folder / 'fresh.txt').write_text(nodes)
        (self.folder / 'fresh.json').write_text('{"published":24,"countries":{"DE":24}}')
        target = self.root / 'out'
        enforce = readme.fresh_quality.enforce_branch_budget
        def trim(directory):
            return enforce(directory, max_bytes=readme.fresh_quality.branch_size_bytes(directory) - 1)
        with patch.object(readme.fresh_quality, 'enforce_branch_budget', side_effect=trim):
            info = readme.build_branch_files(self.folder, None, target)
        self.assertEqual(len((target / 'servers/DE.txt').read_text().splitlines()), 20)
        self.assertEqual(info['iphone_profiles']['countries'], ['DE'])
        self.assertEqual(sign.main(['sign', '--dir', str(target)]), 0)
        self.assertEqual(keep.main(['--prev-dir', str(target), '--verify-publication']), 0)

    def test_missing_profiles_cannot_be_advertised_in_a_signed_snapshot(self):
        (self.folder / 'fresh.json').write_text('{"published":1,"iphone_profiles":{"sing_box":1}}')
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        self.assertEqual(keep.main(['--prev-dir', str(self.folder), '--verify-publication']), 1)

    def test_workflow_screens_legacy_and_collected_lists_before_using_them(self):
        screen = 'packaging/fresh_iphone.py --screen-lists'
        for before in ('packaging/fresh_history.py', 'packaging/fresh_opens.py', 'packaging/fresh_readme.py'):
            self.assertIn(screen, FULL.split(before)[0])
        self.assertEqual(FULL.count(screen), 3)
        good = 'trojan://demo@45.10.1.1:443?sni=ok.example#🇩🇪%2080%20ms\n'
        good = keep.servers.links.to_link(keep.servers.links.parse_link(good)) + '\n'
        bad = good.replace('ok.example', 'printer.lan')
        (self.folder / 'servers').mkdir()
        names = ('fresh.txt', 'reliable.txt', 'servers/DE.txt')
        for name in names:
            (self.folder / name).write_text(good + bad)
        (self.folder / 'fresh.json').write_text('{"published":2,"countries":{"DE":2}}')
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        self.assertEqual(readme.fresh_iphone.main(['--dir', str(self.folder), '--screen-lists']), 0)
        for name in names:
            self.assertEqual((self.folder / name).read_text(), good)
        summary = json.loads((self.folder / 'fresh.json').read_text())
        self.assertEqual((summary['published'], summary['countries']), (1, {'DE': 1}))
        self.assertFalse((self.folder / 'iphone.json').exists())

    def test_collection_minimum_also_applies_after_screening(self):
        source = self.folder / 'fresh.txt'
        source.write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
                          'trojan://demo@45.10.1.2:443?sni=internal.lan#DE\n')
        (self.folder / 'fresh.json').write_text('{"published":2}')
        result = readme.fresh_iphone.screen_lists(self.folder)
        self.assertEqual(result, 1)
        self.assertIn('--screen-lists --dir "$batch" --least 100', script(FULL, 'Collect and check public servers'))
        self.assertEqual(readme.fresh_iphone.main(['--dir', str(self.folder), '--screen-lists', '--least', '2']), 2)

    def test_existing_proxy_list_statistics_are_signed_and_validated(self):
        stamp = '2026-01-02T03:04:05Z'
        repo = readme.fresh_proxy_lists.github_proxy_sources()[0][0]
        row = dict(repo=repo, listed=8, checked=3, alive=2, forged=1, checked_at=stamp)
        path = self.folder / 'proxy-lists.json'
        path.write_text(json.dumps(dict(schema=1, checked_at=stamp, lists=[row])))
        args = ['--prev-dir', str(self.folder), '--verify-publication']
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        self.assertEqual(keep.main(args), 0)
        path.write_text(path.read_text().replace(repo, 'unknown/repo'))
        self.assertFalse(sign.verify_directory(self.folder, self.key.public_key())[0])
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        self.assertEqual(keep.main(args), 1)

    def test_country_proxy_exports_are_signed_and_match_the_main_list(self):
        stamp = '2026-01-02T03:04:05Z'
        proxy = readme.fresh_proxies.MeasuredProxy('http', '45.1.1.1:8080', '45.1.1.1', 8080, 'DE', 100)
        readme.fresh_proxy_countries.write_country_proxies([proxy], self.folder, checked_at=stamp)
        (self.folder / 'proxies.txt').write_text('http://45.1.1.1:8080\n')
        stats = dict(checked_at=stamp, published=1, countries={'DE': 1}, kinds={'http': 1, 'socks5': 0})
        (self.folder / 'proxies.json').write_text(json.dumps(stats))
        target = self.root / 'out'
        readme.build_branch_files(self.folder, None, target, now=stamp)
        args = ['--prev-dir', str(target), '--verify-publication']
        self.assertEqual(sign.main(['sign', '--dir', str(target)]), 0)
        self.assertEqual(keep.main(args), 0)
        for name in ('proxies/countries.json', 'proxies/DE.txt'):
            path = target / name
            original = path.read_bytes()
            path.write_bytes(original.replace(b'45.1.1.1', b'45.1.1.2'))
            self.assertFalse(sign.verify_directory(target, self.key.public_key())[0])
            self.assertEqual(sign.main(['sign', '--dir', str(target)]), 0)
            self.assertEqual(keep.main(args), 1)
            path.write_bytes(original)
            self.assertEqual(sign.main(['sign', '--dir', str(target)]), 0)
        # Opt-outs remove text rows but leave the previous metadata behind.
        (self.folder / 'proxies.txt').write_text('http://45.1.1.2:8080\n')
        (self.folder / 'fresh.json').write_text(json.dumps({'proxies': stats}))
        newer = self.root / 'newer'
        readme.build_branch_files(self.root / 'empty', self.folder, newer, now=stamp)
        self.assertFalse((newer / 'proxies/DE.txt').exists())
        self.assertFalse((newer / 'proxies/countries.json').exists())
        self.assertEqual(sign.main(['sign', '--dir', str(newer)]), 0)
        self.assertEqual(keep.main(['--prev-dir', str(newer), '--verify-publication']), 0)

    def test_signed_proxy_exports_must_match_their_sources(self):
        args = ['--prev-dir', str(self.folder), '--verify-publication']
        proxies = self.folder / 'proxies'
        proxy = 'http://45.1.1.1:8080\n'
        (self.folder / 'proxies.txt').write_text(proxy)
        telegram = readme._load_sibling('fresh_telegram', 'fresh_telegram.py')
        now = readme.datetime.datetime.now(readme.datetime.UTC)
        telegram.write_lists(proxies, [(telegram.Proxy('45.1.1.1', 80), 12, 10)], now.strftime('%Y-%m-%dT%H:%M:%SZ'))
        (proxies / 'http.txt').write_text(proxy)
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        self.assertEqual(keep.main(args), 0)
        for path in (self.folder / 'proxies.txt', proxies / 'http.txt', proxies / 'telegram.txt', proxies / 'telegram.json'):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(original.replace(b'45.1.1.1', b'127.0.0.1'))
                try:
                    self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
                    self.assertEqual(keep.main(args), 1)
                finally:
                    path.write_bytes(original)

    def test_short_signer_accepts_reordered_mixed_protocol_backups(self):
        from tests.unblock.sharing.test_iphone_profiles import _multi_protocol_pool

        measured = [keep.servers.Measured(node, 'DE', 50) for node in _multi_protocol_pool(24)]
        (self.folder / 'fresh.txt').write_text(keep.servers.render_links(measured))
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        updates = self.root / 'updates'
        for name, body in keep.build_updates(measured[::-1], {}).items():
            keep.profiles._atomic_write_bytes(updates / name, body)
        self.assertEqual(sign.main(['sign', '--dir', str(updates), '--base-dir', str(self.folder)]), 0)

    def test_country_files_match_the_exit_labels_in_both_renewals(self):
        nodes = keep.profiles.parse_public_links(
            'trojan://demo@45.10.1.1:443?sni=ok.example#A\n'
            'trojan://demo@45.11.2.2:443?sni=ok.example#B\n')
        measured = [keep.servers.Measured(node, code, 50) for node, code in zip(nodes, ('DE', 'NL'), strict=True)]
        (self.folder / 'fresh.txt').write_text(keep.servers.render_links(measured))
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        updates = self.root / 'updates'
        for name, body in keep.build_updates(measured, {}).items():
            keep.profiles._atomic_write_bytes(updates / name, body)
        args = ['sign', '--dir', str(updates), '--base-dir', str(self.folder)]
        self.assertEqual(sign.main(args), 0)
        for suffix in ('json', 'yaml', 'reliable.txt'):
            with self.subTest(suffix=suffix):
                path = updates / f'servers/DE.{suffix}'
                original = path.read_bytes()
                other = updates / f'servers/NL.{suffix}'
                path.write_bytes(other.read_bytes())
                try:
                    self.assertEqual(sign.main(args), 1)
                    self.assertFalse((updates / 'manifest.sig').exists())
                finally:
                    path.write_bytes(original)
        (self.folder / 'servers').mkdir()
        country = self.folder / 'servers/DE.txt'
        country.write_text(keep.servers.render_links(measured[1:]))
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        self.assertEqual(keep.main(['--prev-dir', str(self.folder), '--verify-publication']), 1)

    def test_short_renewal_tolerates_damaged_optional_life_statistics(self):
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        (self.folder / 'life.json').write_text('[' * 2000 + ']' * 2000)
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        args = ['--prev-dir', str(self.folder), '--engine', 'unused', '--dry-run']
        runner = Mock()
        # Older Python JSON readers raise RecursionError on deep input.
        with patch.object(keep.life, 'load_life', side_effect=RecursionError):
            self.assertEqual(keep.main(args, runner=runner), 2)
            self.assertEqual(len(keep.candidates(self.folder, 1_800_000_000)), 1)
        runner.assert_not_called()

    def test_short_signer_keeps_both_encodings_of_the_same_clash_exit(self):
        from tests.unblock.sharing.test_iphone_profiles import _node

        # Mihomo gets the same UDP default whether the source has opted in explicitly or omitted it.
        rows = [keep.servers.Measured(_node('ss', 1, udp=udp), 'DE', 50) for udp in (True, None)]
        for index, selected in enumerate(rows):
            with self.subTest(index=index):
                (self.folder / 'fresh.txt').write_text(keep.servers.render_links([selected, rows[1 - index]]))
                self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
                updates = self.root / str(index)
                for name, body in keep.build_updates([selected], {}).items():
                    keep.profiles._atomic_write_bytes(updates / name, body)
                self.assertEqual(sign.main(['sign', '--dir', str(updates), '--base-dir', str(self.folder)]), 0)

    def test_ech_download_headers_and_malformed_hosts_are_screened_in_both_jobs(self):
        mobile = readme.fresh_iphone
        path = self.folder / 'fresh.txt'
        server = 'trojan://demo@45.10.1.1:443?sni=ok.example'
        vless = 'vless://00000000-0000-4000-8000-000000000001@45.11.1.1:443?security=tls&type=xhttp'
        def download(host):
            extra = {'downloadSettings': {'address': 'target.example', 'port': 443, 'security': 'tls',
                                          'xhttpSettings': {'headers': {'hOsT': host}}}}
            return vless + '&extra=' + quote(json.dumps(extra))

        for uri, valid in [(server + '&ech=localhost%2Bhttps://1.1.1.1/dns-query', False),
                           (server + '&ech=lookup.example%2Bhttps://1.1.1.1/dns-query', True),
                           (server + '&type=ws&host=internal.lan:443:443', False),
                           (server + '&type=ws&host=127.0.0.1%2F', False),
                           (server + '&type=ws&host=cdn.example:65536', False),
                           (server + '&type=ws&host=[2606:4700:4700::1111]:443', True),
                           (download('printer.lan'), False), (download('cdn.example:443'), True)]:
            with self.subTest(field=uri.split('&')[-1][:28]):
                path.write_text(mobile.links.to_link(mobile.links.parse_link(uri)) + '\n')
                self.assertEqual(bool(keep.candidates(self.folder, 1_800_000_000)), valid)
                self.assertEqual(bool(mobile._profile_input(path)), valid)
                self.assertEqual(bool(readme.fresh_proxies._read_server_list(path, publication=True)), valid)
                self.assertEqual(mobile.screen_lists(self.folder), int(valid))

    def test_download_address_is_checked_separately_from_its_public_tls_name(self):
        mobile = readme.fresh_iphone
        prefix = 'vless://00000000-0000-4000-8000-000000000001@45.11.1.1:443?security=tls&type=xhttp&extra='
        for host in ('printer。home.lan。', '127.0.0.1/', '127.0.0.1:80', 'cdn.example?', 'target.example'):
            with self.subTest(host=host):
                extra = {'downloadSettings': {'address': host, 'port': 443, 'security': 'tls',
                                              'tlsSettings': {'serverName': 'cdn.example'},
                                              'xhttpSettings': {'host': 'cdn.example'}}}
                raw = prefix + quote(json.dumps(extra))
                if host in ('127.0.0.1/', '127.0.0.1:80', 'cdn.example?'):
                    # The 4.6 parser already rejects malformed addresses. Also test the raw list.
                    with self.assertRaises(mobile.model.UnblockError):
                        mobile.links.parse_link(raw)
                else:
                    node = mobile.links.parse_link(raw)
                    self.assertEqual(mobile.safe_public_node(node), host == 'target.example')
                    raw = mobile.links.to_link(node)
                (self.folder / 'fresh.txt').write_text(raw + '\n')
                self.assertEqual(mobile.screen_lists(self.folder), int(host == 'target.example'))

    def test_nested_options_cannot_supply_local_hosts_or_a_broken_dns_port(self):
        from tests.unblock.sharing.test_iphone_profiles import _node

        for node in [_node('ss', 1, plugin='obfs', **{'plugin-opts': {'mode': 'http', 'host': 'localhost'}}),
                     *[_node('wireguard', 2, dns=[value], **{'remote-dns-resolve': True})
                       for value in ('127.0.0.1', 'https://home.lan/query', 'tls://resolver.example:99999')]]:
            with self.subTest(kind=node.kind):
                source = self.folder / 'fresh.txt'
                source.write_text(keep.servers.links.to_link(node) + '\n')
                self.assertFalse(readme.fresh_iphone._profile_input(source))
                self.assertIsNone(readme.fresh_proxies._read_server_list(source, publication=True))

    def test_server_screen_rejects_duplicate_parameters_and_foreign_options(self):
        good = 'trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
        for extra in ('&sni=other.example', '&unrecognized=1'):
            with self.subTest(extra=extra):
                source = self.folder / 'fresh.txt'
                source.write_text(good + good.replace('45.10.1.1', '45.10.1.2').replace('#', extra + '#'))
                readme.fresh_iphone.screen_lists(self.folder)
                self.assertNotIn(extra, source.read_text())
                self.assertEqual('45.10.1.2' in source.read_text(), extra == '&unrecognized=1')
                self.assertTrue(readme.fresh_proxies._read_server_list(source, publication=True))

    def test_short_signer_rejects_options_the_probe_did_not_see(self):
        source = 'trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
        (self.folder / 'fresh.txt').write_text(source)
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        update = self.root / 'updates'
        update.mkdir()
        short = update / 'reliable.txt'
        short.write_text(source)
        readme.fresh_iphone.build(update, max_total_bytes=50000)
        args = ['sign', '--dir', str(update), '--base-dir', str(self.folder)]
        for field in ('sni=other.example&', 'unrecognized=1&'):
            with self.subTest(field=field):
                short.write_text(source.replace('?', '?' + field))
                self.assertEqual(sign.main(args), 1)
                self.assertFalse((update / 'manifest.sig').exists())

    def test_published_phone_profiles_cannot_override_the_default_route(self):
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        readme.fresh_iphone.build(self.folder)
        args = ['--prev-dir', str(self.folder), '--verify-publication']
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        self.assertEqual(keep.main(args), 0)
        for stem in ('iphone', 'servers/iphone.ru'):
            for ext in ('json', 'yaml'):
                path = self.folder / (stem + '.' + ext)
                with self.subTest(profile=path.name):
                    original = path.read_bytes()
                    header = keep.profiles.YAML_UPDATE_HEADER if ext == 'yaml' else b''
                    config = json.loads(original.removeprefix(header))
                    if ext == 'yaml':
                        config['rules'].insert(0, 'MATCH,DIRECT')
                    else:
                        config['route']['rules'].insert(0, {'outbound': 'DIRECT'})
                    path.write_bytes(header + json.dumps(config, ensure_ascii=False).encode())
                    try:
                        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
                        self.assertEqual(keep.main(args), 1)
                    finally:
                        path.write_bytes(original)

    def test_short_signer_rechecks_profile_contents_and_raw_nodes(self):
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        update = self.root / 'updates'
        update.mkdir()
        (update / 'reliable.txt').write_bytes((self.folder / 'fresh.txt').read_bytes().split(b'\n', 2)[2])
        readme.fresh_iphone.build(update, max_total_bytes=50000)
        args = ['sign', '--dir', str(update), '--base-dir', str(self.folder)]
        self.assertEqual(sign.main(args), 0)
        for name, old, bad in [('iphone.json', b'"final":"Open"', b'"final":"DIRECT"'),
                               ('iphone.yaml', b'MATCH,Open', b'MATCH,DIRECT'),
                               ('reliable.txt', b'45.10.1.1', b'127.0.0.1')]:
            with self.subTest(name=name):
                path = update / name
                original = path.read_bytes()
                self.assertIn(old, original)
                path.write_bytes(original.replace(old, bad))
                try:
                    self.assertEqual(sign.main(args), 1)
                    self.assertFalse((update / 'manifest.sig').exists())
                finally:
                    path.write_bytes(original)

    def test_short_signer_accepts_only_exits_from_the_verified_base(self):
        source = 'trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
        (self.folder / 'fresh.txt').write_text(source)
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        update = self.root / 'updates'
        (update / 'servers').mkdir(parents=True)
        for name in ('reliable.txt', 'servers/DE.txt'):
            (update / name).write_text(source)
        readme.fresh_iphone.build(update, max_total_bytes=50000)
        (update / 'servers/DE.txt').rename(update / 'servers/DE.reliable.txt')
        args = ['sign', '--dir', str(update), '--base-dir', str(self.folder)]
        self.assertEqual(sign.main(args), 0)
        for name in ('reliable.txt', 'servers/DE.reliable.txt', 'iphone.json', 'iphone.yaml',
                     'servers/DE.json', 'servers/DE.yaml'):
            with self.subTest(name=name):
                path = update / name
                original = path.read_bytes()
                self.assertIn(b'45.10.1.1', original)
                path.write_bytes(original.replace(b'45.10.1.1', b'45.10.1.2'))
                try:
                    self.assertEqual(sign.main(args), 1)
                    self.assertFalse((update / 'manifest.sig').exists())
                finally:
                    path.write_bytes(original)

    def test_full_publication_rechecks_country_profiles_and_groups_assets(self):
        source = 'trojan://demo@45.10.1.1:443?sni=ok.example#DE\n'
        (self.folder / 'fresh.txt').write_text(source)
        (self.folder / 'servers').mkdir()
        (self.folder / 'servers/DE.txt').write_text(source)
        readme.fresh_iphone.build(self.folder)
        args = ['--prev-dir', str(self.folder), '--verify-publication']
        self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
        self.assertEqual(keep.main(args), 0)
        for name in ('DE.json', 'DE.yaml', 'iphone.srs', 'iphone.mrs'):
            path = self.folder / 'servers' / name
            with self.subTest(name=name):
                original = path.read_bytes()
                path.write_bytes(original.replace(b'45.10.1.1', b'45.10.1.2') if name.startswith('DE')
                                 else original[:-1] + bytes([original[-1] ^ 1]))
                try:
                    self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
                    self.assertEqual(keep.main(args), 1)
                finally:
                    path.write_bytes(original)

    def test_ad_lists_packed_by_another_release_of_zlib_or_zstd_do_not_stop_the_publication(self):
        # The builder and the signer are two machines, and GitHub renews their images one after another.
        def zstd(data, level='-3'):
            return subprocess.run(['zstd', '-q', level, '-c'], input=data, capture_output=True, check=True).stdout

        os.environ['PATH'] = PATH
        phone, compress = readme.fresh_iphone, zlib.compress
        rules = phone.ad_files()
        inside = zlib.decompress(rules['iphone.srs'][4:])
        other = {'iphone.srs': lambda body: b'SRS\x02' + compress(body, 1)}
        lists = {'iphone.srs': inside}
        if shutil.which('zstd'):
            other['iphone.mrs'] = zstd
            lists['iphone.mrs'] = phone._unpacked('iphone.mrs', rules['iphone.mrs'])
        (self.folder / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        args = ['--prev-dir', str(self.folder), '--verify-publication']
        for name, pack in other.items():
            for body, code in ((lists[name], 0), (lists[name][:-9] + b'x' + lists[name][-8:], 1),
                               (lists[name] + b'x', 1), (bytes(phone.MAX_RULE_BYTES + 1), 1)):
                with self.subTest(name=name, size=len(body), code=code):
                    packed = pack(body)
                    self.assertNotEqual(packed, rules[name])
                    with patch.object(phone, 'ad_files', return_value={**rules, name: packed}):
                        phone.build(self.folder)
                    self.assertEqual((self.folder / 'servers' / name).read_bytes(), packed)
                    self.assertEqual(sign.main(['sign', '--dir', str(self.folder)]), 0)
                    self.assertEqual(keep.main(args), code)

    def test_waiting_for_a_signer_does_not_make_the_telegram_list_foreign(self):
        telegram = readme._load_sibling('fresh_telegram', 'fresh_telegram.py')
        args = ['--prev-dir', str(self.folder), '--verify-publication']
        for hours, code in ((2, 0), (30, 1)):
            with self.subTest(hours=hours):
                then = readme.datetime.datetime.now(readme.datetime.UTC) - readme.datetime.timedelta(hours=hours)
                stamp = then.strftime('%Y-%m-%dT%H:%M:%SZ')
                new, out = self.root / f'new{hours}', self.root / f'out{hours}'
                new.mkdir()
                (new / 'fresh.txt').write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
                (new / 'fresh.json').write_text('{"published":1}')
                telegram.write_lists(new, [(telegram.Proxy('45.1.1.1', 80), 12, 10)], stamp)
                readme.build_branch_files(new, None, out, now=stamp)
                self.assertTrue((out / 'proxies/telegram.json').is_file())
                self.assertEqual(sign.main(['sign', '--dir', str(out)]), 0)
                args[1] = str(out)
                self.assertEqual(keep.main(args), code)
        # The builder itself still takes nothing that an earlier run has left behind.
        self.assertEqual(telegram.sync(self.root / 'new2', self.root / 'late', readme.datetime.datetime.now(readme.datetime.UTC)), 0)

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

    def test_proxy_only_run_cannot_import_an_unverified_list_from_the_destination(self):
        (self.folder / 'proxies.txt').write_text('http://45.1.1.1:8080\n')
        (self.folder / 'proxies.json').write_text('{"published":1}')
        other = self.root / 'unverified'
        other.write_text('trojan://demo@45.10.1.1:443?sni=ok.example#DE\n')
        for linked in (True, False):
            with self.subTest(linked=linked):
                out = self.root / str(linked)
                out.mkdir()
                if linked:
                    (out / 'fresh.txt').symlink_to(other)
                else:
                    (out / 'fresh.txt').write_bytes(other.read_bytes())
                with self.assertRaises(ValueError):
                    readme.build_branch_files(self.folder, None, out)
                self.assertEqual(list(out.iterdir()), [out / 'fresh.txt'])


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


@unittest.skipIf(os.name == 'nt', 'runs the shell steps of a workflow, which has Linux only')
class Publication(unittest.TestCase):
    def test_only_one_artifact_id_is_accepted_before_download(self):
        step = 'Require one publication artifact'
        for flow in (FULL, WORKFLOW):
            with self.subTest(workflow=flow.splitlines()[0]):
                publish = flow.split('\n  publish:\n', 1)[1]
                before = publish.split('uses: actions/download-artifact@', 1)[0]
                self.assertIn('ARTIFACT: ${{ needs.sign.outputs.signed }}', before)
                self.assertIn('EXPECTED: ${{ needs.sign.outputs.digest }}', before)
                for value, digest, valid in [('12', 'a' * 64, True), ('', 'a' * 64, False),
                                             ('12,14', 'a' * 64, False), ('0', 'a' * 64, False),
                                             ('12', '', False)]:
                    result = subprocess.run(['/bin/bash', '-e', '-c', script(publish, step)],
                                            env=dict(PATH='', ARTIFACT=value, EXPECTED=digest),
                                            capture_output=True, timeout=10)
                    self.assertEqual(result.returncode == 0, valid, result.stderr)

    def test_signing_requires_one_unsigned_snapshot_and_the_checked_base(self):
        for flow, job in ((FULL, 'collect'), (WORKFLOW, 'check')):
            signer = flow.split('\n  sign:\n', 1)[1].split('\n  publish:\n', 1)[0]
            before, after = signer.split('uses: actions/download-artifact@', 1)
            self.assertIn('SNAPSHOT: ${{ needs.' + job + '.outputs.snapshot }}', before)
            self.assertIn('artifact-ids: ${{ needs.' + job + '.outputs.snapshot }}', after)
            for value, base, valid in [('1', 'a' * 40, True), ('', 'a' * 40, False), ('1,2', 'a' * 40, False),
                                       ('0', 'a' * 40, False), ('3', 'main', flow == FULL)]:
                with self.subTest(job=job, value=value, base=base):
                    result = subprocess.run(['/bin/bash', '-e', '-c', script(before, 'Require one unsigned snapshot')],
                                            env=dict(PATH='', SNAPSHOT=value, BASE=base),
                                            capture_output=True, timeout=10)
                    self.assertEqual(result.returncode == 0, valid, result.stderr)

    def test_future_commit_date_cannot_stop_scheduled_renewals(self):
        stubs = """
gh() { echo 2099-01-01T00:00:00Z; }
date() { if [ "$1" = -d ]; then echo 4070908800; else echo 1800000000; fi; }
"""
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'output'
            subprocess.run(['/bin/bash', '-e', '-c', stubs + script(FULL, 'Is the published list old enough')],
                           cwd=tmp, capture_output=True, check=True, timeout=10,
                           env=dict(PATH='', EVENT='schedule', CHAIN='', GITHUB_REPOSITORY='org/project',
                                    GITHUB_OUTPUT=str(output)))
            self.assertEqual(output.read_text().strip(), 'run=true')

    def test_archive_must_be_local_and_bounded_before_hashing(self):
        for flow in (FULL, WORKFLOW):
            for case in ('linked_folder', 'linked_file', 'oversized'):
                with self.subTest(flow=flow.splitlines()[0], case=case), tempfile.TemporaryDirectory() as tmp:
                    folder = Path(tmp)
                    download = folder / 'download'
                    if case == 'linked_folder':
                        download.symlink_to(folder, target_is_directory=True)
                    else:
                        download.mkdir()
                    archive = download / 'snapshot.tar'
                    if case == 'linked_file':
                        archive.symlink_to(folder / 'other')
                    with tarfile.open(archive, 'w') as bundle:
                        bundle.addfile(tarfile.TarInfo('iphone.json'))
                    if case == 'oversized':
                        with archive.open('ab') as stream:
                            stream.truncate((20 << 20) + 1)
                    with archive.open('rb') as stream:
                        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                    verify = 'sha256sum() { echo read > hashed; return 1; }\n' + script(flow, 'Check publication files')
                    result = subprocess.run(['/bin/bash', '-e', '-c', verify], cwd=tmp, capture_output=True,
                                            env=dict(PATH='/bin:/usr/bin', RUNNER_TEMP=tmp, EXPECTED=digest),
                                            timeout=10)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse((folder / 'hashed').exists())

    def test_even_a_matching_archive_cannot_install_links_or_hidden_files(self):
        for flow, dest in [(FULL, 'publish-servers'), (WORKFLOW, 'updates')]:
            verify = script(flow, 'Check publication files')
            for name in ('servers/DE.json', '.git/config', 'servers/.gitattributes', 'unrelated/file',
                         'servers/unlisted.js', 'proxies/extra.txt', 'other.html'):
                with self.subTest(dest=dest, name=name), tempfile.TemporaryDirectory() as tmp:
                    folder = Path(tmp)
                    (folder / 'download').mkdir()
                    archive = folder / 'download/snapshot.tar'
                    with tarfile.open(archive, 'w') as bundle:
                        member = tarfile.TarInfo(name)
                        if name.endswith('.json'):
                            member.type = tarfile.SYMTYPE
                            member.linkname = 'other.json'
                        bundle.addfile(member)
                    result = subprocess.run(['/bin/bash', '-e', '-c', verify], cwd=tmp, capture_output=True,
                                            env=dict(PATH='/bin:/usr/bin:/sbin:/usr/sbin', RUNNER_TEMP=tmp,
                                                     EXPECTED=hashlib.sha256(archive.read_bytes()).hexdigest()),
                                            timeout=10)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse((folder / dest / name).is_symlink())
                    self.assertFalse((folder / dest / name).exists())

    def test_partial_files_of_failed_collectors_never_reach_the_builder(self):
        steps = [('Collect and check public servers', 'fresh.json'),
                 ('Collect and check free proxies', 'proxies.json'),
                 ('Check where services open', 'opens.json')]
        for name, file in steps:
            cases = [(1, 0), (2, 0), (0, 0)]
            if file == 'fresh.json':
                cases.extend([(0, 1), (0, 2)])
            for rc, screen_rc in cases:
                with self.subTest(file=file, rc=rc, screen_rc=screen_rc), tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp) / 'fresh'
                    work.mkdir()
                    (work / 'survival.json').write_text('{}')
                    stub = """
python() {
  if [ "$1" = packaging/fresh_iphone.py ]; then return "${SCREEN_RC:-0}"; fi
  while [ "$1" != --out-dir ]; do shift; done
  mkdir -p "$2"
  echo '{}' > "$2/$FILE"
  echo 'fixture' > "$2/${FILE%.json}.txt"
  if [ "$FILE" = proxies.json ]; then
    mkdir "$2/proxies"
    echo '{}' > "$2/proxies/countries.json"
  fi
  return "$RC"
}
"""
                    result = subprocess.run(['/bin/bash', '-e', '-c', stub + script(FULL, name)], cwd=tmp,
                                            env=dict(PATH='/bin:/usr/bin', FILE=file, RC=str(rc), SCREEN_RC=str(screen_rc), RUNNER_TEMP=tmp,
                                                     GITHUB_OUTPUT=str(Path(tmp) / 'output')),
                                            capture_output=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual((work / file).exists(), rc == 0 and screen_rc == 0)
                    if file == 'proxies.json':
                        self.assertEqual((work / 'proxies/countries.json').exists(), rc == 0)
                    self.assertTrue((work / 'survival.json').exists())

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
            for name in (*sign._ROOT_FILES, '.gitattributes', '.gitmodules', '.gitignore'):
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

    def test_only_the_archive_sealed_by_the_signing_job_is_unpacked(self):
        for flow, source, dest in [(FULL, 'publish', 'publish-servers'), (WORKFLOW, 'updates', 'updates')]:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                head, after = flow.split('\n  publish:\n', 1)
                collect, before = head.split('\n  sign:\n', 1)
                self.assertNotIn('secrets.', collect + after)
                self.assertIn('id: upload', before)
                self.assertIn('signed: ${{ steps.upload.outputs.artifact-id }}', before)
                self.assertIn('digest: ${{ steps.seal.outputs.digest }}', before)
                self.assertIn('path: ${{ runner.temp }}/snapshot.tar', before)
                self.assertLess(before.index('fresh_sign.py sign'), before.index('Seal publication files'))
                self.assertLess(before.index('Seal publication files'), before.index('id: upload'))
                self.assertIn('artifact-ids: ${{ needs.sign.outputs.signed }}', after)
                self.assertIn('EXPECTED: ${{ needs.sign.outputs.digest }}', after)
                seal = script(before, 'Seal publication files')
                verify = script(after, 'Check publication files')
                (folder / source).mkdir()
                (folder / source / 'manifest.sig').write_bytes(b'fixture')
                (folder / source / 'iphone.json').write_bytes(b'{}')
                if flow == FULL:
                    (folder / source / 'proxies').mkdir()
                    (folder / source / 'proxies/DE.txt').write_bytes(b'http://45.1.1.1:8080\n')
                    (folder / source / 'proxies/countries.json').write_bytes(b'{}')
                    (folder / source / 'proxy-lists.json').write_bytes(b'{}')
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
                for file in (folder / 'original').rglob('*'):
                    if file.is_file():
                        self.assertEqual((folder / dest / file.relative_to(folder / 'original')).read_bytes(),
                                         file.read_bytes())
