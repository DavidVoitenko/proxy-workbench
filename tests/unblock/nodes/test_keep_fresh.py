# SPDX-License-Identifier: GPL-3.0-only
"""Offline checks for the short renewal, including the actual workflow shell steps."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from textwrap import dedent
import types
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from tests.support.unix_text import setUpModule  # noqa: F401  unittest calls it

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('keep_fresh', ROOT / 'packaging/keep_fresh.py')
keep = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(keep)
sign = keep.fresh_sign
WORKFLOW = (ROOT / '.github/workflows/keep-fresh.yml').read_text(encoding='utf-8')
FULL = (ROOT / '.github/workflows/fresh-servers.yml').read_text(encoding='utf-8')


def host(index):
    return f'45.{20 + index // 250}.{index % 250}.1'


def link(index):
    return f'trojan://pw@{host(index)}:443?sni=ok.example#Old'


def contents(directory):
    return {p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob('*') if p.is_file()}


def before_signing(files):
    return {name: data.split(b'\n', 2)[2] if data.startswith(b'# signed ') else data
            for name, data in files.items() if name not in ('report.json', 'manifest.txt', 'manifest.sig')}


class ShortRenewal(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.before = self.root / 'before'
        self.out = self.root / 'updates'
        (self.before / 'servers').mkdir(parents=True)
        self.key = Ed25519PrivateKey.generate()
        self.enterContext(mock.patch.object(keep.signed_list, 'KEYS', (self.key.public_key().public_bytes_raw().hex(),)))
        self.pauses = []
        self.calls = []
        self.liars = set()
        self.log = io.StringIO()

    def sign(self, path, *options, key=True):
        env = {sign.ENV_KEY: self.key.private_bytes_raw().hex()} if key else {}
        with mock.patch.object(sign.os, 'environ', env), contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log):
            return sign.main(['sign', '--dir', str(path), *options])

    def snapshot(self, count=24):
        for name, body in {
            'fresh.txt': '\n'.join(map(link, range(count))) + '\n',
            'reliable.txt': link(count - 1) + '\n',
            'fresh.json': '{}', 'history.json': '{}', 'life.json': '{}', 'stability.json': '{}',
            'opens.json': '{}', 'proxies.txt': 'previous proxies', 'report.json': '{}',
            'servers/SE.txt': link(550), 'servers/SE.json': '{}', 'servers/SE.yaml': '{}',
            'servers/DE.txt': link(551), 'servers/DE.json': '{}', 'servers/DE.yaml': '{}',
            'iphone.json': '{}', 'iphone.yaml': '{}', 'README.md': 'full check',
        }.items():
            (self.before / name).write_text(body, encoding='utf-8')
        self.assertEqual(self.sign(self.before, '--time', '2026-12-25T10:00:00Z'), 0)

    def pages(self, *, input, env, **kwargs):
        self.assertLessEqual(int(env['SEEDTOOL_HONEST_BUDGET']), keep.HONEST_SECONDS)
        rows = [{'at': i, 'plain': 3, 'other': 0, 'forged': node['server'] in self.liars} for i, node in enumerate(json.loads(input))]
        return types.SimpleNamespace(stdout=json.dumps(rows))

    def cli(self, runner, *options):
        def either(command, **kwargs):
            return self.pages(**kwargs) if command[1:] == ['--honest'] else runner(command, **kwargs)
        with contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log):
            return keep.main(['--engine', 'fake', '--prev-dir', str(self.before), '--out-dir', str(self.out), *options],
                             runner=either, sleeper=self.pauses.append)

    def engine(self, command, *, input, timeout, **kwargs):
        self.assertEqual(command, ['fake', '--placed'])
        self.assertEqual(os.environ['SEEDTOOL_SPEED_BUDGET'], '0')
        self.assertLessEqual(timeout, 90)
        hosts = [node['server'] for node in json.loads(input)]
        self.calls.append(hosts)
        rows = [{'at': i, 'delay': 60, 'country': 'NL' if i % 2 else 'DE'} for i in range(len(hosts))]
        return types.SimpleNamespace(stdout=json.dumps(rows))

    def test_sample_prioritizes_short_list_and_stability_and_excludes_unsafe_endpoints(self):
        self.snapshot(330)
        now = 1_800_000_000
        stable = keep.profiles.parse_public_links(link(310))[0]
        runs = tuple(now - x * 3600 for x in range(1, 8))
        state = keep.quality.StabilityState(runs, {keep.life.server_key(stable): (127, runs[-1])})
        keep.quality.save_stability(self.before / 'stability.json', state, '2026-12-25T10:00:00Z')
        extra = [link(329), link(10).replace('ok.example', 'internal.lan'), link(550).replace(host(550), '127.1'),
                 link(551).replace('ok.example', '127.0.0.1'), link(552).replace('pw', 'x' * 5000)]
        with (self.before / 'fresh.txt').open('a', encoding='utf-8') as stream:
            stream.write('\n'.join(extra))
        with mock.patch.object(keep.servers.left_out, 'load', return_value={keep.servers.left_out._digest(host(0) + '/32')}):
            sample = keep.candidates(self.before, now)
        hosts = [row.node.server for row in sample]
        self.assertEqual(hosts[:2], [host(329), host(310)])
        self.assertEqual(len(set(hosts)), 300)
        self.assertEqual(len(hosts), 300)
        self.assertNotIn(host(0), hosts)
        self.assertNotIn(host(328), hosts)
        self.assertTrue(all(keep.quality.suspicious_reason(row.node) is None for row in sample))

    def test_dry_run_checks_twice_builds_both_formats_and_writes_nothing(self):
        self.snapshot(320)
        before = contents(self.root)
        with mock.patch.object(keep.profiles, '_atomic_write_bytes', side_effect=AssertionError('unexpected write')):
            self.assertEqual(self.cli(self.engine, '--dry-run'), 0, self.log.getvalue())
        self.assertEqual(self.pauses, [60])
        self.assertEqual([len(batch) for batch in self.calls], [300, 300])
        self.assertEqual(self.calls[0], self.calls[1])
        self.assertIn('files=9', self.log.getvalue())
        self.assertIn('dry_run=True', self.log.getvalue())
        self.assertEqual(before, contents(self.root))

    def test_rejects_spoofs_exit_country_changes_and_dropouts_including_profile_fallbacks(self):
        self.snapshot(26)
        dropped = set()

        def engine(*args, **kwargs):
            rows = json.loads(self.engine(*args, **kwargs).stdout)
            if len(self.calls) == 1:
                rows[0]['forged'] = True
                rows[1]['exit'] = '127.0.0.1'
                rows[2]['country'] = 'XX'
                rows[3]['country'] = ''
                dropped.update(self.calls[0][:4])
            else:
                rows[0]['country'] = 'ES'
                rows.pop()
                dropped.update((self.calls[1][0], self.calls[1][-1]))
            return types.SimpleNamespace(stdout=json.dumps(rows))

        self.assertEqual(self.cli(engine), 0, self.log.getvalue())
        self.assertEqual([len(batch) for batch in self.calls], [26, 22])
        self.assertIn('verified=20', self.log.getvalue())
        self.assertEqual(set(contents(self.out)), {
            'reliable.txt', 'iphone.json', 'iphone.yaml',
            'servers/DE.reliable.txt', 'servers/DE.json', 'servers/DE.yaml',
            'servers/NL.reliable.txt', 'servers/NL.json', 'servers/NL.yaml',
        })
        expected = set(self.calls[0]) - dropped
        for stem, wanted in [('iphone', expected), ('servers/DE', set(self.calls[1][::2]) - dropped),
                             ('servers/NL', set(self.calls[1][1::2]) - dropped)]:
            sb = json.loads((self.out / (stem + '.json')).read_bytes())
            clash = json.loads((self.out / (stem + '.yaml')).read_bytes().split(b'\n', 1)[1])
            self.assertEqual({row['server'] for row in sb['outbounds'] if row['type'] == 'trojan'}, wanted)
            self.assertEqual({row['server'] for row in clash['proxies']}, wanted)
            path = 'reliable.txt' if stem == 'iphone' else stem + '.reliable.txt'
            nodes = keep.profiles.parse_public_links((self.out / path).read_text(encoding='utf-8'))
            self.assertTrue(nodes)
            self.assertLessEqual({node.server for node in nodes}, wanted)

    def test_a_server_with_false_pages_leaves_the_short_lists_at_once(self):
        self.snapshot(26)
        self.liars = {host(3), host(4)}
        self.assertEqual(self.cli(self.engine), 0, self.log.getvalue())
        self.assertIn('verified=24', self.log.getvalue())
        for path, data in contents(self.out).items():
            for liar in self.liars:
                self.assertNotIn(liar.encode(), data, path)

    def test_the_owner_with_most_servers_does_not_fill_the_whole_sample(self):
        self.snapshot(400)
        others = [f'trojan://own{i}@46.{i}.1.1:443?sni=ok.example#Other' for i in range(160)]
        with (self.before / 'fresh.txt').open('a', encoding='utf-8') as stream:
            stream.write('\n'.join(others))
        hosts = [row.node.server for row in keep.candidates(self.before, 1_800_000_000)]
        self.assertEqual(len(hosts), 300)
        self.assertEqual(sum(name.startswith('46.') for name in hosts), 150)

    def test_nineteen_distinct_exits_leave_everything_untouched(self):
        self.snapshot(20)
        before = contents(self.root)

        def engine(*args, **kwargs):
            rows = json.loads(self.engine(*args, **kwargs).stdout)
            rows[0]['exit'] = rows[2]['exit'] = '93.184.216.34'
            return types.SimpleNamespace(stdout=json.dumps(rows))

        self.assertEqual(self.cli(engine), 2)
        self.assertIn('verified=19', self.log.getvalue())
        self.assertEqual(contents(self.root), before)

    def test_slow_but_working_server_is_not_labelled_reliable_in_its_country(self):
        self.snapshot()

        def engine(*args, **kwargs):
            rows = json.loads(self.engine(*args, **kwargs).stdout)
            rows[0]['delay'] = 5000
            return types.SimpleNamespace(stdout=json.dumps(rows))

        self.assertEqual(self.cli(engine), 0, self.log.getvalue())
        slow = self.calls[0][0]
        for path in ('reliable.txt', 'servers/DE.reliable.txt'):
            links = (self.out / path).read_text(encoding='utf-8')
            self.assertNotIn(slow, {node.server for node in keep.profiles.parse_public_links(links)})

    def test_country_profiles_left_in_place_count_towards_the_profile_budget(self):
        self.snapshot()
        self.assertEqual(self.cli(self.engine), 0)
        sizes = {name: len(data) for name, data in contents(self.out).items() if name.endswith(('.json', '.yaml'))}
        self.out = self.root / 'smaller'
        # SE has no new results. Its two old files must still fit after the merge.
        with mock.patch.object(keep.profiles, 'MAX_PROFILES_TOTAL_BYTES', sum(sizes.values())):
            self.assertEqual(self.cli(self.engine), 0)
        self.assertTrue((self.out / 'iphone.json').is_file())
        self.assertEqual(len(list(self.out.glob('servers/*.json'))), 1)
        self.assertEqual(len(list(self.out.glob('servers/*.yaml'))), 1)

    def test_smaller_country_replacement_can_make_room_for_the_global_profiles(self):
        self.snapshot()
        self.assertEqual(self.cli(self.engine), 0)
        expected = contents(self.out)
        limit = sum(len(data) for name, data in expected.items() if name.endswith(('.json', '.yaml'))) + 4
        # A previous larger country profile will be replaced in the same snapshot.
        (self.before / 'servers/DE.json').write_bytes(b'{}' + b' ' * (limit - 1000))
        self.assertEqual(self.sign(self.before), 0)
        self.out = self.root / 'next'
        with mock.patch.object(keep.profiles, 'MAX_PROFILES_TOTAL_BYTES', limit):
            self.assertEqual(self.cli(self.engine), 0, self.log.getvalue())
        self.assertEqual(contents(self.out), expected)

    def test_short_updates_fit_the_full_collector_budget_without_trimming_its_files(self):
        self.snapshot()
        self.assertEqual(self.cli(self.engine), 0)
        expected = contents(self.out)
        before = contents(self.before)
        # The full collector measures the branch before the report and signature headers.
        original = before_signing(before)
        required = {name: data for name, data in expected.items() if '/' not in name}
        limit = sum(map(len, (original | required).values()))
        self.out = self.root / 'only-global'
        with mock.patch.object(keep.quality, 'BRANCH_MAX_BYTES', limit):
            self.assertEqual(self.cli(self.engine), 0, self.log.getvalue())
        self.assertEqual(contents(self.out), required)
        self.out = self.root / 'too-small'
        with mock.patch.object(keep.quality, 'BRANCH_MAX_BYTES', limit - 1):
            self.assertEqual(self.cli(self.engine), 2)
        self.assertFalse(self.out.exists())
        self.assertEqual(contents(self.before), before)

    def test_signed_short_lists_do_not_use_more_space_each_time(self):
        self.snapshot()

        def fixed_country(*args, **kwargs):
            rows = json.loads(self.engine(*args, **kwargs).stdout)
            for row in rows:
                row['country'] = 'DE'
            return types.SimpleNamespace(stdout=json.dumps(rows))

        self.assertEqual(self.cli(fixed_country), 0)
        expected = contents(self.out)
        self.assertEqual(self.sign(self.out, '--base-dir', str(self.before)), 0)
        shutil.copytree(self.out, self.before, dirs_exist_ok=True)
        before = contents(self.before)
        self.out = self.root / 'second'
        sizes = {name: len(data) for name, data in before_signing(before).items()}
        self.assertEqual(keep.check_snapshot(self.before), sizes)
        with mock.patch.object(keep.quality, 'BRANCH_MAX_BYTES', sum(sizes.values())):
            self.assertEqual(self.cli(fixed_country), 0, self.log.getvalue())
        self.assertEqual(contents(self.out), expected)
        self.assertEqual(contents(self.before), before)

    def test_output_must_be_separate_from_the_input_snapshot(self):
        self.snapshot()
        before = contents(self.before)
        self.out = self.before / 'updates'
        self.assertEqual(self.cli(self.engine), 1)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.sign(self.before, '--base-dir', str(self.before)), 1)
        self.assertEqual(contents(self.before), before)

    def test_timeout_and_malformed_input_fail_closed(self):
        self.snapshot()
        for error in (subprocess.TimeoutExpired('fake', 90), ValueError('private-details')):
            self.assertEqual(self.cli(mock.Mock(side_effect=error)), 1)
        self.assertNotIn('private-details', self.log.getvalue())
        (self.before / 'fresh.txt').write_text(link(49), encoding='utf-8')
        self.assertEqual(self.cli(self.engine), 1)
        (self.before / 'manifest.sig').write_bytes(b'x' * (keep.opens.SIG_MAX_BYTES + 1))
        self.assertEqual(self.cli(self.engine), 1)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.out.exists())

    def test_full_and_partial_signatures_still_open_in_44_and_45(self):
        # signed_list and opens.verify_manifest_file are identical in both releases.
        from proxy_workbench.unblock.nodes import opens, signed_list

        self.snapshot(120)
        original = contents(self.before)
        self.assertEqual(self.cli(self.engine), 0, self.log.getvalue())
        stamp = '2026-12-25T10:30:00Z'
        self.assertEqual(self.sign(self.out, '--base-dir', str(self.before), '--time', stamp), 0)
        updated = original | contents(self.out)
        public = (self.key.public_key().public_bytes_raw().hex(),)
        now = opens.parse_utc(stamp)
        for snapshot in (original, updated):
            manifest, signature = snapshot['manifest.txt'], snapshot['manifest.sig']
            self.assertTrue(manifest.startswith(b'version 1\n'))
            for name in ('fresh.txt', 'servers/DE.txt', 'reliable.txt', 'servers/DE.reliable.txt', 'opens.json'):
                if name == 'servers/DE.reliable.txt' and snapshot is original:
                    continue
                raw = snapshot[name]
                self.assertTrue(opens.verify_manifest_file(name, raw, manifest, signature, keys=public, now=now), name)
                self.assertFalse(opens.verify_manifest_file(name, raw + b'x', manifest, signature, keys=public, now=now))
                if name.endswith('.txt'):
                    self.assertTrue(raw.startswith(f'# signed 1 {name} '.encode()))
                    body = signed_list.proved(name, raw, public)
                    self.assertEqual(body, raw.split(b'\n', 1)[1])
                    self.assertTrue(signed_list.whole(raw, body, now=now))
        self.assertEqual(original['fresh.txt'], updated['fresh.txt'])
        self.assertNotEqual(original['reliable.txt'], updated['reliable.txt'])

    def test_partial_signing_preserves_the_full_snapshot_and_proves_all_outputs(self):
        self.snapshot()
        before = contents(self.before)
        self.assertEqual(self.cli(self.engine), 0, self.log.getvalue())
        opts = ['--base-dir', str(self.before)]
        self.assertEqual(self.sign(self.out, *opts, key=False), 1)
        self.assertFalse((self.out / 'manifest.sig').exists())
        self.assertEqual(self.sign(self.out, *opts), 0)
        self.assertNotIn(self.key.private_bytes_raw().hex(), self.log.getvalue())
        self.assertEqual(contents(self.before), before)
        merged = self.root / 'published'
        shutil.copytree(self.before, merged)
        shutil.copytree(self.out, merged, dirs_exist_ok=True)
        self.assertTrue(sign.verify_directory(merged, self.key.public_key())[0])
        for path, data in before.items():
            if path not in contents(self.out):
                self.assertEqual((merged / path).read_bytes(), data, path)
        for path in ('reliable.txt', 'servers/DE.reliable.txt', 'servers/NL.reliable.txt'):
            raw = (merged / path).read_bytes()
            self.assertEqual(keep.signed_list.proved(path, raw, keep.signed_list.KEYS), raw.split(b'\n', 1)[1])
        (merged / 'servers/DE.reliable.txt').write_bytes(b'changed')
        self.assertFalse(sign.verify_directory(merged, self.key.public_key())[0])
        (self.before / 'fresh.txt').write_bytes(b'changed')
        self.assertEqual(self.sign(self.out, *opts), 1)
        self.assertFalse((self.out / 'manifest.sig').exists())

    def test_partial_signing_refuses_changes_to_full_files(self):
        self.snapshot()
        self.assertEqual(self.cli(self.engine), 0)
        (self.out / 'servers/DE.txt').write_text(link(20), encoding='utf-8')
        self.assertEqual(self.sign(self.out, '--base-dir', str(self.before)), 1)
        self.assertFalse((self.out / 'manifest.sig').exists())

    def test_partial_signing_rejects_an_incomplete_or_oversized_profile_pair(self):
        self.snapshot()
        self.assertEqual(self.cli(self.engine), 0)
        path = self.out / 'servers/DE.yaml'
        path.unlink()
        options = ['--base-dir', str(self.before)]
        for contents in (None, b'', b'x' * (keep.profiles.MAX_PROFILE_BYTES + 1)):
            with self.subTest(length=None if contents is None else len(contents)):
                if contents is not None:
                    path.write_bytes(contents)
                self.assertEqual(self.sign(self.out, *options), 1)
                self.assertFalse((self.out / 'manifest.sig').exists())

    def test_full_snapshot_includes_new_short_country_paths_and_keeps_full_lists(self):
        import fresh_readme
        self.snapshot(20)
        nodes = keep.profiles.parse_public_links((self.before / 'fresh.txt').read_text(encoding='utf-8'))
        rows = [keep.servers.Measured(node, 'DE', 50) for node in nodes]
        for name, items in [('reliable.txt', rows[:3]), ('fresh.txt', rows)]:
            (self.before / name).write_text(keep.servers.render_links(items), encoding='utf-8')
        (self.before / 'fresh.json').write_text(json.dumps({
            'checked_at': '2026-12-25T10:00:00Z', 'published': 20, 'countries': {'DE': 20},
        }), encoding='utf-8')
        # The profiles with switches keep a reserve of their own and have a test of their own.
        self.enterContext(mock.patch.object(fresh_readme.fresh_iphone, 'ad_files', side_effect=ValueError))
        fresh_readme.build_branch_files(self.before, None, self.out)
        for name, expected in [('DE.txt', 20), ('DE.reliable.txt', 3)]:
            body = (self.out / 'servers' / name).read_text(encoding='utf-8')
            self.assertEqual(len(keep.profiles.parse_public_links(body)), expected)
        original = contents(self.out)
        original.pop('servers/DE.reliable.txt')
        tight = self.root / 'tight'
        limit = sum(map(len, original.values()))
        budget = fresh_readme.fresh_quality.enforce_branch_budget
        with mock.patch.object(fresh_readme.fresh_quality, 'BRANCH_MAX_BYTES', limit), mock.patch.object(
            fresh_readme.fresh_quality, 'enforce_branch_budget', side_effect=lambda path: budget(path, max_bytes=limit),
        ):
            fresh_readme.build_branch_files(self.before, None, tight)
        self.assertEqual(contents(tight), original)


class SwitchesTakeOnlyFreeRoom(unittest.TestCase):
    def test_a_country_list_is_never_cut_for_the_profiles_with_switches(self):
        import fresh_readme
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        before = root / 'before'
        before.mkdir()
        nodes = [keep.profiles.parse_public_links(
            f'trojan://p{i}@{"de" if i % 2 else "us"}{i}.example.com:443?sni=s{i}.example.com#{"DE" if i % 2 else "US"} {i}')[0]
            for i in range(60)]
        rows = [keep.servers.Measured(node, 'DE' if i % 2 else 'US', 50) for i, node in enumerate(nodes)]
        for name, items in [('reliable.txt', rows[:20]), ('fresh.txt', rows)]:
            (before / name).write_text(keep.servers.render_links(items), encoding='utf-8')
        (before / 'fresh.json').write_text(json.dumps({
            'checked_at': '2026-12-25T10:00:00Z', 'published': 60, 'countries': {'DE': 30, 'US': 30}}), encoding='utf-8')
        lists = {}
        for room in (None, 0):
            out = root / f'out{room}'
            with mock.patch.object(fresh_readme.fresh_iphone, 'ad_files', side_effect=ValueError):
                fresh_readme.build_branch_files(before, None, root / 'plain') if room is None else None
            limit = fresh_readme.fresh_quality.branch_size_bytes(root / 'plain') + 200 * 1024 if room == 0 else 8 << 20
            with mock.patch.object(fresh_readme.fresh_quality, 'BRANCH_MAX_BYTES', limit):
                fresh_readme.build_branch_files(before, None, out)
            lists[room] = {p.name: p.read_bytes() for p in (out / 'servers').glob('??.txt')}
            self.assertEqual((out / 'servers/iphone.en.json').is_file(), room is None)
        self.assertEqual(lists[None], lists[0])
        self.assertEqual({p.name: p.read_bytes() for p in (root / 'plain/servers').glob('??.txt')}, lists[0])


def step(name):
    script = WORKFLOW.split('      - name: ' + name + '\n', 1)[1].split('        run: |\n', 1)[1]
    return dedent(re.split(r'\n(?= {0,9}\S)', script, maxsplit=1)[0])


class WorkflowContract(unittest.TestCase):
    def test_only_the_short_write_shares_the_lock_and_the_signer_is_separate(self):
        head, publish = WORKFLOW.split('\n  publish:\n', 1)
        check, sign_job = head.split('\n  sign:\n', 1)
        self.assertIn("cron: '22,52 * * * *'", check)
        self.assertIn('RANDOM', step('Spread scheduled checks'))
        self.assertIn('default: true', check)
        self.assertIn("github.ref == format('refs/heads/{0}', github.event.repository.default_branch)", check)
        self.assertLessEqual(sum(map(int, re.findall(r'timeout-minutes: (\d+)', WORKFLOW))), 10)
        self.assertIn('timeout-minutes: 1\n', publish)
        self.assertIn('group: keep-fresh', check)
        self.assertNotIn('group: fresh-servers', check)
        self.assertIn('group: fresh-servers\n  cancel-in-progress: false', FULL)
        self.assertIn('group: fresh-servers\n      cancel-in-progress: false', publish)
        self.assertIn("if: needs.check.outputs.publish == 'true'", publish)
        self.assertNotIn('contents: write', check)
        self.assertNotIn('checkout@', publish)
        self.assertEqual(WORKFLOW.count('secrets.'), 1)
        self.assertNotIn('secrets.', check)
        self.assertIn("if: steps.probe.outputs.publish == 'true'", check)
        self.assertIn("if: steps.ready.outputs.publish == 'true'", check)
        self.assertIn("if: needs.check.outputs.publish == 'true' && needs.check.outputs.snapshot != ''", sign_job)
        self.assertIn('ref: ${{ needs.check.outputs.base }}', sign_job)
        self.assertIn('artifact-ids: ${{ needs.check.outputs.snapshot }}', sign_job)
        self.assertIn('contents: read', sign_job)
        self.assertNotIn(': write', sign_job)
        self.assertNotIn('group: fresh-servers', sign_job)
        self.assertIn('needs: [check, sign]', publish)
        signer = sign_job.split('      - name: Sign only', 1)[1].split('\n      - ', 1)[0]
        self.assertIn('python -I packaging/fresh_sign.py sign', signer)
        self.assertIn('LIST_SIGNING_KEY: ${{ secrets.LIST_SIGNING_KEY }}', signer)
        self.assertIn('--base-dir snapshot', signer)
        self.assertNotIn('LIST_SIGNING_KEY', publish)


@unittest.skipIf(os.name == 'nt', 'the workflow runs on Linux')
class WorkflowShell(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.root / 'output'
        self.updates = self.root / 'updates'
        self.updates.mkdir()
        (self.updates / 'servers').mkdir()
        self.files = ['reliable.txt', 'iphone.json', 'iphone.yaml', 'manifest.txt', 'manifest.sig',
                      'servers/DE.reliable.txt', 'servers/DE.json', 'servers/DE.yaml']
        for path in [*self.files, 'fresh.txt', 'servers/DE.txt', 'servers/badge.svg']:
            (self.updates / path).write_text('fixture', encoding='utf-8')

    def shell(self, name, stubs, **env):
        self.output.write_text('', encoding='utf-8')
        # Empty PATH: even an unexpected command cannot reach git, gh, the engine or the network.
        return subprocess.run(
            ['/bin/bash', '-e', '-c', dedent(stubs) + '\n' + step(name)],
            cwd=self.root, capture_output=True, text=True, timeout=10,
            env=dict(PATH='', RUNNER_TEMP=str(self.root), GITHUB_OUTPUT=str(self.output),
                     GITHUB_REPOSITORY='org/project', **env),
        )

    def test_dry_run_too_few_and_probe_errors_cannot_reach_the_signer(self):
        for dry, code, published in [('true', 0, False), ('', 2, False), ('', 1, False), ('', 0, True)]:
            with self.subTest(dry=dry, code=code):
                result = self.shell('Recheck the short list', 'python() { echo "$*"; return "$RC"; }',
                                    DRY_RUN=dry, RC=str(code))
                self.assertEqual(result.returncode, int(code == 1), result.stderr)
                self.assertEqual('--dry-run' in result.stdout, dry == 'true')
                self.assertEqual(self.output.read_text().strip(), 'publish=true' if published else '')

    def test_full_workflow_has_priority_even_before_acquiring_the_lock(self):
        for status in ('true', 'false', 'error'):
            result = self.shell('Yield to a running or pending full renewal', '''
                timeout() { shift; "$@"; }
                gh() { [[ "$*" == *"fresh-servers.yml"* && "$STATUS" != error ]] && echo "$STATUS"; }
            ''', STATUS=status)
            self.assertEqual(result.returncode == 0, status != 'error', result.stderr)
            self.assertEqual(self.output.read_text().strip(), 'publish=true' if status == 'false' else '')

    def publish(self, case, age=0):
        result = self.shell('Apply the signed updates to a single parentless snapshot', '''
            date() { echo 2000; }
            timeout() { shift; "$@"; }
            gh() {
              [[ "$*" == *"fresh-servers.yml"* ]] || return 98
              if [[ "$CASE" == silent || ( "$CASE" == blink && "$attempt" == 1 ) ]]; then
                return 1
              elif [[ "$CASE" == busy || ( "$CASE" == queued && "$attempt" == 2 ) ]]; then
                echo true
              else
                echo false
              fi
            }
            git() {
              case "$1" in
                init|config|cat-file) ;;
                fetch) echo fetch >> "$GITHUB_OUTPUT" ;;
                rev-parse)
                  if [[ "$attempt" == 1 || "$CASE" == refused ]]; then echo "$BASE"
                  elif [[ "$CASE" == lost ]]; then echo pushed
                  else echo newer; fi ;;
                diff) [[ "$CASE" != conflict ]] ;;
                read-tree|add) echo "$*" >> "$GITHUB_OUTPUT" ;;
                show) echo 2026-12-26T10:00:00Z ;;
                write-tree) echo tree ;;
                commit-tree)
                  echo "$* $GIT_COMMITTER_DATE" >> "$GITHUB_OUTPUT"
                  echo pushed ;;
                push)
                  echo "$*" >> "$GITHUB_OUTPUT"
                  [[ "$attempt" != 1 && "$CASE" != refused ]] ;;
                *) return 99 ;;
              esac
            }
        ''', BASE='a' * 40, CASE=case, STARTED=str(2000 - age))
        self.assertEqual(result.returncode, int(case in ('refused', 'silent')), result.stderr)
        return self.output.read_text().splitlines()

    def test_push_retries_from_latest_tree_only_over_unrelated_changes(self):
        calls = self.publish('unrelated')
        base = 'a' * 40
        self.assertEqual([x for x in calls if x.startswith('read-tree')], ['read-tree ' + base, 'read-tree newer'])
        self.assertEqual([x for x in calls if x.startswith('push')], [
            f'push --force-with-lease=refs/heads/servers:{head} https://github.com/org/project.git pushed:refs/heads/servers'
            for head in (base, 'newer')
        ])
        additions = [call.split()[3:] for call in calls if call.startswith('add ')]
        self.assertEqual(len(additions), 2)
        for paths in additions:
            self.assertCountEqual(paths, self.files)
        self.assertEqual(calls.count('commit-tree tree -m Recheck reliable public servers 2026-12-26T10:00:00Z'), 2)

    def test_new_lists_lost_ack_delayed_jobs_and_repeated_refusal(self):
        for case, pushes in [('conflict', 1), ('lost', 1), ('refused', 3)]:
            with self.subTest(case=case):
                calls = self.publish(case)
                self.assertEqual(sum(x.startswith('push ') for x in calls), pushes)
        self.assertEqual(self.publish('late', age=540), [])

    def test_yields_if_a_full_run_arrives_after_preflight_or_during_retry(self):
        for case, pushes in [('busy', 0), ('queued', 1)]:
            with self.subTest(case=case):
                calls = self.publish(case)
                self.assertEqual(sum(call.startswith('push ') for call in calls), pushes)
                self.assertEqual(calls.count('fetch'), pushes)

    def test_one_unanswered_question_does_not_drop_the_checked_lists(self):
        # Without an answer nothing is pushed, but the next attempt asks again.
        for case, pushes in [('blink', 1), ('silent', 0)]:
            with self.subTest(case=case):
                self.assertEqual(sum(call.startswith('push ') for call in self.publish(case)), pushes)


if __name__ == '__main__':
    unittest.main()
