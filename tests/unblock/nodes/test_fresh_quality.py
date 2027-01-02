# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_quality.py and its integration in fresh_* robots."""
from __future__ import annotations

import contextlib
import datetime
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.unblock.nodes import links, public_nodes, signed_list
from proxy_workbench.unblock.nodes.model import Node

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str, rel_path: str):
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_quality = _load('fresh_quality', 'packaging/fresh_quality.py')
fresh_servers = _load('fresh_servers', 'packaging/fresh_servers.py')
fresh_history = _load('fresh_history', 'packaging/fresh_history.py')
fresh_readme = _load('fresh_readme', 'packaging/fresh_readme.py')
fresh_report = _load('fresh_report', 'packaging/fresh_report.py')
fresh_sign = _load('fresh_sign', 'packaging/fresh_sign.py')
left_out = _load('left_out', 'packaging/left_out.py')

UUID1 = '11111111-1111-4111-8111-111111111111'
UUID2 = '22222222-2222-4222-8222-222222222222'


def _node(kind, server, port=443, name='', **extra):
    if kind == 'vless':
        opts = {'type': 'vless', 'server': server, 'port': port, 'uuid': UUID1, 'tls': True, 'servername': 'sni.example'}
    elif kind == 'trojan':
        opts = {'type': 'trojan', 'server': server, 'port': port, 'password': 'pw', 'sni': 'sni.example'}
    elif kind == 'ss':
        opts = {'type': 'ss', 'server': server, 'port': port, 'cipher': 'aes-128-gcm', 'password': 'pw'}
    elif kind == 'hysteria2':
        opts = {'type': 'hysteria2', 'server': server, 'port': port, 'password': 'pw', 'sni': 'sni.example'}
    elif kind == 'wireguard':
        opts = {
            'type': 'wireguard', 'server': server, 'port': port, 'ip': '172.16.0.2',
            'private-key': 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=',
            'public-key': 'BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=',
        }
    else:
        opts = {'type': kind, 'server': server, 'port': port}
    opts.update(extra)
    return Node.build(opts, name, 'public')


class AntiSpoofingTests(unittest.TestCase):
    def test_filters_local_plain_warp_and_spoofed_sni(self):
        good_tls = _node('trojan', '45.10.1.1', name='DE good')
        good_hy2_skip = _node('hysteria2', '45.10.1.2', sni='cdn.example', **{'skip-cert-verify': True})
        local_host = _node('trojan', '127.0.0.1')
        private_host = _node('trojan', '10.0.0.5')
        plain_vless = Node.build(
            {'type': 'vless', 'server': '45.10.1.3', 'port': 80, 'uuid': UUID1, 'tls': False},
            'plain', 'public',
        )
        warp_host = _node('wireguard', 'engage.cloudflareclient.com', port=2408)
        warp_ip = _node('wireguard', '162.159.192.1', port=2408)
        spoof_sni_ip = _node('hysteria2', '45.10.1.4', sni='127.0.0.1', **{'skip-cert-verify': True})
        spoof_sni_local = _node('hysteria2', '45.10.1.5', sni='vpn.local', **{'skip-cert-verify': True})
        spoof_ws_host = _node(
            'trojan', '45.10.1.6',
            **{'network': 'ws', 'ws-opts': {'path': '/', 'headers': {'Host': 'internal.lan'}}},
        )
        nodes = [
            good_tls, good_hy2_skip, local_host, private_host, plain_vless,
            warp_host, warp_ip, spoof_sni_ip, spoof_sni_local, spoof_ws_host,
        ]
        clean, reasons = fresh_quality.filter_suspicious_nodes(nodes)
        self.assertEqual([n.server for n in clean], ['45.10.1.1', '45.10.1.2'])
        self.assertEqual(reasons, {
            'local_transport_host': 1,
            'not_public_host': 2,
            'plain_transport': 1,
            'spoofed_sni': 2,
            'warp_endpoint': 2,
        })

    def test_valid_global_exit_ip_and_engine_row_filtering(self):
        self.assertEqual(fresh_quality.valid_global_exit_ip('93.184.216.34'), '93.184.216.34')
        self.assertEqual(fresh_quality.valid_global_exit_ip('::ffff:93.184.216.34'), '93.184.216.34')
        for bad in ('', None, 123, '127.0.0.1', '10.0.0.1', '192.168.1.1', '169.254.1.1', '224.0.0.1', '::1', 'not-an-ip'):
            self.assertIsNone(fresh_quality.valid_global_exit_ip(bad), bad)

        batch = [_node('trojan', f'45.10.1.{i}') for i in range(1, 5)]
        payload = json.dumps([
            {'at': 0, 'delay': 80, 'country': 'DE', 'exit': '93.184.216.34'},
            {'at': 1, 'delay': 50, 'country': 'DE', 'forged': True},
            {'at': 2, 'delay': 60, 'country': 'DE', 'exit': '127.0.0.1'},
            {'at': 3, 'delay': fresh_quality.MAX_SANE_DELAY_MS + 1, 'country': 'DE'},
        ])
        measured, opened = fresh_servers._parse_engine_rows(payload, batch)
        self.assertEqual(opened, 1)
        self.assertEqual(len(measured), 1)
        self.assertEqual(measured[0].exit_ip, '93.184.216.34')


class DeduplicationTests(unittest.TestCase):
    def test_dedupes_same_endpoint_under_different_names_and_options(self):
        v1 = _node('vless', '45.10.2.1', uuid=UUID1, name='A', **{'client-fingerprint': 'random'})
        v2 = _node('vless', '45.10.2.1', uuid=UUID2, name='B', **{'client-fingerprint': 'chrome'})
        v3 = _node('vless', '45.10.2.1', uuid=UUID1, name='C', **{'skip-cert-verify': True})
        v4 = _node('vless', '45.10.2.1', uuid=UUID1, name='D', servername='other.example')
        kept, dropped = fresh_quality.dedupe_candidates([v1, v2, v3, v4], max_per_endpoint=2)
        self.assertEqual(len(kept), 2)
        self.assertEqual(dropped, 2)
        self.assertEqual(kept[0].options.get('client-fingerprint'), 'chrome')

        rows = [
            fresh_servers.Measured(v1, 'DE', 120),
            fresh_servers.Measured(v2, 'DE', 90),
            fresh_servers.Measured(v3, 'DE', 40),
            fresh_servers.Measured(_node('trojan', '45.10.2.9'), 'DE', 110, exit_ip='93.184.216.34'),
            fresh_servers.Measured(_node('trojan', '45.10.3.9'), 'DE', 150, exit_ip='93.184.216.34'),
        ]
        # Only the fastest entry of one endpoint stays (v3, 40 ms). The second door to the machine behind 93.184.216.34
        # stays too, but after all machines have had their first place.
        rows.append(fresh_servers.Measured(_node('trojan', '45.10.4.9'), 'DE', 900))
        chosen = fresh_servers.choose_for_country(rows, limit=10, per_subnet=3)
        self.assertEqual([(r.node.server, r.delay) for r in chosen],
                         [('45.10.2.1', 40), ('45.10.2.9', 110), ('45.10.4.9', 900), ('45.10.3.9', 150)])
        # The short list and the iPhone profiles have room for one door only.
        single, lost = fresh_quality.dedupe_measured(rows, fresh_servers.rank_key)
        self.assertEqual(({r.node.server for r in single}, lost), ({'45.10.2.1', '45.10.2.9', '45.10.4.9'}, 3))


class DoubleCheckTests(unittest.TestCase):
    def test_double_check_pauses_drops_dropouts_and_country_flips(self):
        n_ok = _node('trojan', '45.20.1.1', name='ok')
        n_drop = _node('trojan', '45.20.1.2', name='drop')
        n_flip = _node('trojan', '45.20.1.3', name='flip')
        sample_links = '\n'.join(links.to_link(n) for n in (n_ok, n_drop, n_flip)).encode()

        calls = []
        sleeps = []

        async def ok_fetch(url):
            return sample_links

        def runner(cmd, *, input, **kwargs):
            batch = json.loads(input)
            calls.append((len(batch), int(fresh_servers.os.environ.get('SEEDTOOL_SPEED_BUDGET', '-1'))))
            if len(calls) == 1:
                return types.SimpleNamespace(stdout=json.dumps([
                    {'at': i, 'delay': 100 + i * 20, 'country': 'DE'}
                    for i in range(len(batch))
                ]))
            # Pass 2: n_ok stays DE, n_flip changes to NL, n_drop is absent.
            out = []
            for idx, item in enumerate(batch):
                if item['server'] == '45.20.1.1':
                    out.append({'at': idx, 'delay': 140, 'country': 'DE', 'kbps': 8000})
                elif item['server'] == '45.20.1.3':
                    out.append({'at': idx, 'delay': 80, 'country': 'NL'})
            return types.SimpleNamespace(stdout=json.dumps(out))

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'out'
            with contextlib.redirect_stdout(io.StringIO()):
                rc = fresh_servers.main(
                    [
                        '--engine', '/fake/engine', '--out-dir', str(out_dir),
                        '--recheck-wait', '60', '--recheck-budget', '180',
                        '--speed-budget', '90', '--least', '1',
                    ],
                    fetch=ok_fetch,
                    runner=runner,
                    sleeper=sleeps.append,
                    now='2026-12-26T10:00:00Z',
                )
            self.assertEqual(rc, 0)
            self.assertEqual(sleeps, [60.0])
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][1], 0)
            self.assertEqual(calls[1][0], 3)
            self.assertGreater(calls[1][1], 0)
            summary = json.loads((out_dir / 'fresh.json').read_text(encoding='utf-8'))
            self.assertEqual(summary['published'], 1)
            self.assertEqual(summary['recheck'], {
                'wait_s': 60, 'tested': 3, 'passed': 1, 'country_changed': 1,
            })
            self.assertTrue((out_dir / 'reliable.txt').is_file())
            self.assertTrue((out_dir / 'stability.json').is_file())

    def test_double_check_keeps_previous_list_when_too_few_survive(self):
        n1 = _node('trojan', '45.20.2.1')
        n2 = _node('trojan', '45.20.2.2')
        sample_links = '\n'.join(links.to_link(n) for n in (n1, n2)).encode()

        async def ok_fetch(url):
            return sample_links

        calls = [0]

        def runner(cmd, *, input, **kwargs):
            calls[0] += 1
            if calls[0] == 1:
                return types.SimpleNamespace(stdout=json.dumps([
                    {'at': 0, 'delay': 100, 'country': 'DE'},
                    {'at': 1, 'delay': 110, 'country': 'DE'},
                ]))
            return types.SimpleNamespace(stdout='[]')

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'out'
            with contextlib.redirect_stderr(io.StringIO()):
                rc = fresh_servers.main(
                    ['--engine', '/fake/engine', '--out-dir', str(out_dir), '--recheck-wait', '30', '--least', '1'],
                    fetch=ok_fetch,
                    runner=runner,
                    sleeper=lambda s: None,
                )
            self.assertEqual(rc, 2)
            self.assertFalse((out_dir / 'fresh.txt').exists())


class StabilityTests(unittest.TestCase):
    def test_24h_stability_ranks_consistent_above_flapping_and_new(self):
        t0 = 1_798_200_000
        step = 3 * 3600
        k_solid = '0000000000000001'
        k_flap = '0000000000000002'
        k_new = '0000000000000003'

        state = fresh_quality.StabilityState()
        for i in range(6):
            passed = {k_solid} | ({k_flap} if i % 2 == 0 else set())
            state = fresh_quality.update_stability(state, passed, t0 + i * step)

        self.assertEqual(fresh_quality.prospective_24h(state, k_solid, t0 + 6 * step), (7, 7))
        self.assertEqual(fresh_quality.prospective_24h(state, k_flap, t0 + 6 * step), (4, 7))
        self.assertEqual(fresh_quality.prospective_24h(state, k_new, t0 + 6 * step), (1, 1))

        self.assertEqual(fresh_quality.stability_tier(7, 7), 0)
        self.assertEqual(fresh_quality.stability_tier(4, 7), 3)
        self.assertEqual(fresh_quality.stability_tier(1, 1), 4)

        # After 25 hours with no new passes, old entries are pruned.
        pruned = fresh_quality.update_stability(state, {k_new}, t0 + 6 * step + 25 * 3600)
        self.assertEqual(list(pruned.entries), [k_new])
        self.assertEqual(len(pruned.run_times), 1)

    def test_stability_bounds_and_hostile_file_recovery(self):
        t0 = 1_798_200_000
        entries = {f'{i:016x}': (1, t0) for i in range(50)}
        state = fresh_quality.StabilityState((t0,), entries)
        bounded = fresh_quality.update_stability(
            state, {f'{i:016x}' for i in range(50)}, t0 + 3600, max_entries=10, max_bytes=400
        )
        self.assertLessEqual(len(bounded.entries), 10)
        self.assertLessEqual(len(fresh_quality.format_stability(bounded, '').encode('utf-8')), 400)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(fresh_quality.load_stability(None), fresh_quality.StabilityState((), {}))
            for name, raw in (
                ('bad.json', b'{nope'),
                ('schema.json', b'{"schema":2,"runs":[],"entries":{}}'),
                ('bool.json', b'{"schema":true,"runs":[],"entries":{}}'),
                ('unsorted.json', json.dumps({'schema': 1, 'runs': [100, 200], 'entries': {}}).encode()),
                ('bad_mask.json', json.dumps({'schema': 1, 'runs': [200], 'entries': {'000000000000000a': [9, 100]}}).encode()),
            ):
                p = root / name
                p.write_bytes(raw)
                loaded = fresh_quality.load_stability(p, now_ts=1000)
                if name == 'bad_mask.json':
                    self.assertEqual(loaded.run_times, (200,), name)
                else:
                    self.assertEqual(loaded.run_times, (), name)
                self.assertEqual(loaded.entries, {}, name)

            out = root / 'stability.json'
            fresh_quality.save_stability(out, bounded, '2026-12-26T10:00:00Z')
            reloaded = fresh_quality.load_stability(out, now_ts=t0 + 7200)
            self.assertEqual(reloaded, bounded)

    def test_ranking_uses_24h_stability_over_raw_delay(self):
        solid = fresh_servers.Measured(_node('trojan', '45.30.1.1'), 'DE', 250, passes_24h=7, attempts_24h=7)
        flap = fresh_servers.Measured(_node('trojan', '45.30.2.1'), 'DE', 50, passes_24h=3, attempts_24h=7)
        brand_new = fresh_servers.Measured(_node('trojan', '45.30.3.1'), 'DE', 20, passes_24h=1, attempts_24h=1)
        chosen = fresh_servers.choose_for_country([brand_new, flap, solid], limit=10)
        self.assertEqual([r.node.server for r in chosen], ['45.30.1.1', '45.30.2.1', '45.30.3.1'])


class ReliableListAndSigningTests(unittest.TestCase):
    def test_select_reliable_enforces_diversity_stability_and_caps(self):
        rows = [
            fresh_servers.Measured(
                _node('trojan', f'45.40.1.{i}'), 'DE', 80 + i, kbps=5000, checks=6, passes_24h=6, attempts_24h=6,
            )
            for i in range(1, 5)
        ] + [
            fresh_servers.Measured(
                _node('vless', f'45.40.{10 + i}.1'), 'DE', 100 + i, kbps=4000, checks=6, passes_24h=6, attempts_24h=6,
            )
            for i in range(6)
        ] + [
            fresh_servers.Measured(
                _node('ss', f'45.41.{i}.1'), 'NL', 90 + i, kbps=6000, checks=6, passes_24h=6, attempts_24h=6,
            )
            for i in range(1, 5)
        ] + [
            fresh_servers.Measured(
                _node('hysteria2', '45.42.1.1', sni='127.0.0.1', **{'skip-cert-verify': True}),
                'JP', 20, kbps=20000, checks=10, passes_24h=8, attempts_24h=8,
            ),
        ]
        reliable = fresh_quality.select_reliable(rows, rank_fn=fresh_servers.rank_key, limit=8, per_country=3, per_subnet=1)
        self.assertLessEqual(len(reliable), 8)
        self.assertNotIn('45.42.1.1', {r.node.server for r in reliable})
        self.assertEqual(sum(1 for r in reliable if r.country == 'DE'), 3)
        self.assertEqual(sum(1 for r in reliable if r.node.server.startswith('45.40.1.')), 1)
        # First two servers come from distinct countries (interleaved).
        self.assertEqual(len({reliable[0].country, reliable[1].country}), 2)

    def test_select_reliable_survives_a_country_whose_only_server_repeats_a_subnet(self):
        def row(host, country, delay):
            return fresh_servers.Measured(_node('trojan', host), country, delay, checks=6, passes_24h=6, attempts_24h=6)
        reliable = fresh_quality.select_reliable(
            [row('45.40.1.1', 'DE', 80), row('45.40.1.2', 'PL', 90)], rank_fn=fresh_servers.rank_key, per_subnet=1)
        self.assertEqual([r.country for r in reliable], ['DE'])

    def test_reliable_txt_is_published_signed_linked_and_cleaned(self):
        priv = Ed25519PrivateKey.generate()
        pub_hex = priv.public_key().public_bytes_raw().hex()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_dir, out_dir = root / 'new', root / 'out'
            new_dir.mkdir()
            (new_dir / 'fresh.txt').write_text(
                'trojan://pw@45.50.1.1:443?sni=sni.example#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2080%20ms\n',
                encoding='utf-8',
            )
            (new_dir / 'reliable.txt').write_text(
                'trojan://pw@45.50.1.1:443?sni=sni.example#%F0%9F%87%A9%F0%9F%87%AA%20Germany%2080%20ms\n',
                encoding='utf-8',
            )
            (new_dir / 'fresh.json').write_text(json.dumps({
                'schema': 1, 'checked_at': '2026-12-26T10:00:00Z',
                'asked': 1, 'opened': 1, 'answered': 1, 'published': 1, 'countries': {'DE': 1},
            }), encoding='utf-8')
            (new_dir / 'stability.json').write_text(
                fresh_quality.format_stability(
                    fresh_quality.StabilityState((1_798_279_200,), {'0123456789abcdef': (1, 1_798_279_200)}),
                    '2026-12-26T10:00:00Z',
                ),
                encoding='utf-8',
            )

            info = fresh_readme.build_branch_files(new_dir, None, out_dir)
            self.assertTrue(info['has_reliable'])
            self.assertTrue((out_dir / 'reliable.txt').is_file())
            self.assertTrue((out_dir / 'stability.json').is_file())
            readme = (out_dir / 'README.md').read_text(encoding='utf-8')
            self.assertIn('reliable.txt', readme)
            self.assertNotIn('!', readme)
            self.assertNotIn('—', readme)

            import base64
            from cryptography.hazmat.primitives import serialization
            seed = priv.private_bytes(
                serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption(),
            )
            old_key = fresh_servers.os.environ.get(fresh_sign.ENV_KEY)
            fresh_servers.os.environ[fresh_sign.ENV_KEY] = base64.b64encode(seed).decode('ascii')
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(fresh_sign.main(['sign', '--dir', str(out_dir), '--time', '2026-12-26T10:00:00Z']), 0)
            finally:
                if old_key is None:
                    fresh_servers.os.environ.pop(fresh_sign.ENV_KEY, None)
                else:
                    fresh_servers.os.environ[fresh_sign.ENV_KEY] = old_key

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(out_dir), '--public-key', pub_hex]), 0)
            raw_rel = (out_dir / 'reliable.txt').read_bytes()
            self.assertTrue(raw_rel.startswith(b'# signed 1 reliable.txt '))
            self.assertIsNotNone(signed_list.proved('reliable.txt', raw_rel, (pub_hex,)))
            manifest = (out_dir / 'manifest.txt').read_text(encoding='utf-8')
            self.assertIn(' reliable.txt\n', manifest)

            digests = frozenset([fresh_sign.hashlib.sha256(b'45.50.1.1/32').hexdigest()])
            removed = left_out.clean(out_dir, digests)
            self.assertGreaterEqual(removed, 3)


class SurvivalBucketsAndBudgetTests(unittest.TestCase):
    def test_survival_buckets_and_report_validation(self):
        rows = [
            {'t': '2026-12-25T00:00:00Z', 'servers': 100},
            {'t': '2026-12-25T01:00:00Z', 'servers': 100, 'survival': {'tested': 100, 'alive': 95}},
            {'t': '2026-12-25T04:00:00Z', 'servers': 100, 'survival': {'tested': 100, 'alive': 92}},
            {'t': '2026-12-25T10:00:00Z', 'servers': 100, 'survival': {'tested': 100, 'alive': 88}},
        ]
        buckets = fresh_quality.summarize_survival_buckets(rows)
        self.assertEqual(buckets, {
            'about_1h': {'runs': 1, 'tested': 100, 'alive': 95, 'pct': 95},
            'about_3h': {'runs': 1, 'tested': 100, 'alive': 92, 'pct': 92},
            'about_6h': {'runs': 1, 'tested': 100, 'alive': 88, 'pct': 88},
        })
        self.assertEqual(
            fresh_quality.sanitize_survival_buckets({'about_1h': {'runs': True, 'tested': 10, 'alive': 5}}),
            {},
        )

        # Report reads history.json and includes survival_by_age when present.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prev, new, live = root / 'prev', root / 'new', root / 'live.json'
            prev.mkdir(); new.mkdir()
            (root / 'history.json').write_text(fresh_history.format_history(rows), encoding='utf-8')
            now = datetime.datetime(2026, 12, 25, 12, tzinfo=datetime.timezone.utc)
            built = fresh_report.build_report(root, prev, new, live, now)
            self.assertEqual(built[-1]['survival_by_age'], buckets)

        # README shows honest age buckets without ! or —.
        md = fresh_readme.render_readme(
            {'checked_at': '2026-12-25T10:00:00Z', 'published': 100, 'countries': {'DE': 100}},
            None,
            survival={'tested': 100, 'alive': 88, 'age_min': 360},
            survival_buckets=buckets,
        )
        self.assertIn('about 6 hours ago 88 %', md)
        self.assertIn('about 1 h: 95 %, about 3 h: 92 %, about 6 h: 88 %', md)
        self.assertNotIn('!', md)
        self.assertNotIn('—', md)

    def test_enforce_branch_budget_trims_country_files_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            servers_dir = root / 'servers'
            servers_dir.mkdir()
            (root / 'fresh.txt').write_text('keep\n', encoding='utf-8')
            (root / 'reliable.txt').write_text('keep\n', encoding='utf-8')
            big = ''.join(f'trojan://pw@45.60.{i // 200}.{1 + i % 200}:443#DE{i}\n' for i in range(100))
            (servers_dir / 'DE.txt').write_text(big, encoding='utf-8')
            before = fresh_quality.branch_size_bytes(root)
            after = fresh_quality.enforce_branch_budget(root, max_bytes=1500, min_country_lines=20)
            self.assertLess(after, before)
            self.assertLessEqual(after, 1500)
            self.assertEqual((root / 'fresh.txt').read_text(encoding='utf-8'), 'keep\n')
            self.assertEqual((root / 'reliable.txt').read_text(encoding='utf-8'), 'keep\n')
            self.assertGreaterEqual(len((servers_dir / 'DE.txt').read_text(encoding='utf-8').splitlines()), 20)


class PublicSourcesLicenseTests(unittest.TestCase):
    def test_lists_with_many_dead_servers_are_late_and_all_have_license_metadata(self):
        data = json.loads(public_nodes.CATALOG.read_text(encoding='utf-8'))
        licenses = data.get('licenses')
        self.assertIsInstance(licenses, dict)
        # Measured on 2 January 2027: of the servers that only these lists name, hardly one in a hundred worked.
        late_ids = ['matin-vless', 'metafetch', 'freedom-v2ray', 'barry-far-sub1', 'hamedcode-vless']
        late_ids.append('nirevil-vless')        # a good list, but almost all of its servers stand in the others as well
        by_id = {s.id: s for s in public_nodes.catalog()}
        for sid in (*late_ids, 'morpheus-verified'):
            self.assertIn(sid, by_id)
            self.assertEqual(by_id[sid].late, sid in late_ids, sid)
            lic = licenses.get(sid)
            self.assertIsInstance(lic, dict, sid)
            self.assertIn(lic.get('spdx'), ('MIT', 'GPL-3.0', 'Apache-2.0'), sid)
            self.assertTrue(str(lic.get('url', '')).startswith('https://'), sid)


if __name__ == '__main__':
    unittest.main()
