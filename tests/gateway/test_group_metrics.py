"""Per-group local time series and the Grafana dashboard, on synthetic data only."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import errno
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import (
    server as gateway, stats as gateway_stats, group_metrics as gm, group_ports, home_metrics,
)
from tests.support.offline_guard import offline_network


NOW = 1_700_000_000           # 2023-11-14 22:13:20 UTC
DAY = 1_699_920_000           # 2023-11-14 00:00 UTC
NEXT_DAY = DAY + 86400
YESTERDAY = DAY - 86400
MONTH = 1_698_796_800         # 2023-11-01 00:00 UTC
NEXT_MONTH = 1_701_388_800    # 2023-12-01 00:00 UTC
POLICY = dict(schema=1, rules=[dict(match='private.example.test', action='block'),
                               dict(match='192.0.2.0/24', action='allow')])
DASHBOARD = Path(__file__).resolve().parents[2] / 'integrations' / 'grafana' / 'proxy-workbench.json'
IDS = dict(settled='0123456789abcdef', held='fedcba9876543210', unlimited='00112233445566aa',
           rolled='aabbccddeeff0011', spent='1111222233334444')
SECRETS = ('Germany secret', 'vip-tag', 'pool-private', '8901', '8902', '8903', '8904', '8905',
           'private.example.test', '192.0.2.', 'deadbeefdeadbeef', *IDS.values())


def group(key, port, **changes):
    item = dict(id=IDS[key], name='Germany secret', port=port, protocol='all', country='DE',
                max_latency=0, tag='vip-tag', pool_id='pool-private', selection=['deadbeefdeadbeef'],
                limit_bytes=None, period='total', used_bytes=0, period_start=None, route_policy=POLICY)
    item.update(changes)
    return item


def config(*groups, reserved=()):
    return dict(schema=1, groups=list(groups), reserved=sorted(reserved))


def standard():
    return config(
        group('settled', 8901, limit_bytes=1_000_000, period='day', used_bytes=250_000, period_start=DAY),
        group('held', 8902, limit_bytes=500_000, period='month', used_bytes=100_000, period_start=MONTH),
        group('unlimited', 8903, used_bytes=7),
        group('rolled', 8904, limit_bytes=300_000, period='day', used_bytes=40_000, period_start=YESTERDAY),
        group('spent', 8905, limit_bytes=64, used_bytes=64),
        reserved=(IDS['held'], IDS['rolled']))


def parse_prometheus(text):
    """Strict reader for the subset of text format 0.0.4 the generators emit."""
    types, samples = {}, {}
    for line in text.splitlines():
        if line.startswith('# HELP '):
            continue
        if line.startswith('# TYPE '):
            _, _, name, kind = line.split(' ')
            types[name] = kind
            continue
        match = re.fullmatch(r'([a-z_]+)(?:\{(.*)\})? (-?[0-9]+(?:\.[0-9]+)?)', line)
        assert match, line
        name, raw, value = match.groups()
        labels = dict(re.findall(r'([a-z_]+)="([^"\\]*)"', raw or ''))
        assert types.get(name), f'{name} has no TYPE line'
        samples.setdefault(name, []).append((labels, float(value)))
    return types, samples


class Evaluator:
    """Evaluate the restricted PromQL used by the dashboard against generated samples."""

    def __init__(self, types, samples):
        self.types, self.samples = types, samples

    def select(self, name, matchers=None):
        if name not in self.samples:
            raise AssertionError(f'{name} is not produced by any generator')
        wanted = dict(re.findall(r'([a-z_]+)="([^"]*)"', matchers or ''))
        known = {label for labels, _ in self.samples[name] for label in labels}
        if set(wanted) - known:
            raise AssertionError(f'{name} has no label {set(wanted) - known}')
        return [(labels, value) for labels, value in self.samples[name]
                if all(labels.get(k) == v for k, v in wanted.items())]

    def __call__(self, expr):
        name = r'([a-z_]+)(?:\{([^}]*)\})?'
        if match := re.fullmatch(name, expr):
            return self.select(*match.groups())
        if match := re.fullmatch(name + r' == 1', expr):
            return [(labels, value) for labels, value in self.select(*match.groups()) if value == 1]
        if match := re.fullmatch(r'time\(\) - ' + name, expr):
            return [(labels, NOW + 60 - value) for labels, value in self.select(*match.groups())]
        if match := re.fullmatch(r'rate\(' + name + r'\[\$__rate_interval\]\)', expr):
            assert self.types[match.group(1)] == 'counter', expr
            return self.select(*match.groups())
        if match := re.fullmatch(name + ' / ' + name, expr):
            left, right = self.select(*match.groups()[:2]), self.select(*match.groups()[2:])
            index = {}
            for labels, value in right:
                key = frozenset(labels.items())
                assert key not in index, f'{expr}: duplicate right-hand series'
                index[key] = value
            return [(labels, value / index[frozenset(labels.items())]) for labels, value in left
                    if frozenset(labels.items()) in index]
        raise AssertionError(f'unsupported expression shape: {expr}')


class GroupMetricsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        # Reading counters must never start a listener.
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener opened')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'dashboard'
        self.enterContext(patch.object(gm, 'time', SimpleNamespace(time=lambda: NOW)))

    def save(self, doc, *, raw=None):
        path = self.home / group_ports.CONFIG
        path.write_text(raw if raw is not None else json.dumps(doc), encoding='utf-8')
        return path

    def assertClean(self, text):
        for marker in (*SECRETS, str(self.home), 'DE"', 'http'):
            self.assertNotIn(marker, text)

    def cli(self, *options, status=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = gm.main(['--data', str(self.home), *options])
        self.assertEqual(actual, status, log.getvalue())
        self.assertClean(log.getvalue())
        return log.getvalue()

    def test_counters_follow_budget_rules_without_counting_reservations(self):
        self.save(standard())
        data = gm.sample(self.home)
        name = {key: gm.pseudonym(value) for key, value in IDS.items()}
        self.assertEqual((data['snapshot'], data['configured'], data['reservations_open'], data['t']),
                         ('ok', 5, 2, NOW))
        self.assertEqual(data['groups'][name['settled']], dict(
            period='day', limited=True, limit_bytes=1_000_000, reservation_open=False, used_bytes=250_000,
            used_bytes_lower_bound=None, remaining_bytes=750_000, reset_at=NEXT_DAY))
        # An open reservation is not usage: only the checkpoint is a lower bound.
        self.assertEqual(data['groups'][name['held']], dict(
            period='month', limited=True, limit_bytes=500_000, reservation_open=True, used_bytes=None,
            used_bytes_lower_bound=100_000, remaining_bytes=None, reset_at=NEXT_MONTH))
        # Unlimited groups are not metered, whatever the file says.
        self.assertEqual(data['groups'][name['unlimited']], dict(
            period='total', limited=False, limit_bytes=None, reservation_open=False, used_bytes=None,
            used_bytes_lower_bound=None, remaining_bytes=None, reset_at=None))
        # The reserved window ended and no listener reserved the next one.
        self.assertEqual(data['groups'][name['rolled']], dict(
            period='day', limited=True, limit_bytes=300_000, reservation_open=True, used_bytes=0,
            used_bytes_lower_bound=None, remaining_bytes=300_000, reset_at=NEXT_DAY))
        self.assertEqual(data['groups'][name['spent']]['remaining_bytes'], 0)

    def test_settled_counters_match_the_group_manager(self):
        self.save(standard())
        manager = group_ports.GroupPorts(self.home, clock=lambda: NOW)
        self.addCleanup(manager.close)
        status = {item['id']: item['budget'] for item in manager.status()['groups']}
        data = gm.sample(self.home)['groups']
        for key in ('settled', 'spent'):
            ours, theirs = data[gm.pseudonym(IDS[key])], status[IDS[key]]
            self.assertEqual((ours['used_bytes'], ours['remaining_bytes'], ours['reset_at']),
                             (theirs['used_bytes'], theirs['remaining_bytes'], theirs['reset_at']))
        # The manager charges a held group its whole limit; the metrics do not.
        self.assertEqual(status[IDS['held']]['used_bytes'], 500_000)
        self.assertIsNone(data[gm.pseudonym(IDS['held'])]['used_bytes'])

    def test_outputs_hold_no_names_ports_identifiers_or_rules(self):
        self.save(standard())
        data = gm.sample(self.home)
        for text in (gm.render_json(data), gm.render_prometheus(data)):
            self.assertClean(text)
        self.assertClean(self.cli('--format', 'prometheus'))
        self.assertEqual(json.loads(self.cli()), json.loads(gm.render_json(data)))

    def test_pseudonyms_are_stable_keyed_and_unrelated_to_ids(self):
        label = gm.pseudonym(IDS['settled'])
        self.assertRegex(label, r'g[0-9a-f]{16}')
        self.assertEqual(label, gm.pseudonym(IDS['settled']))
        self.assertNotEqual(label, gm.pseudonym(IDS['settled'], b'k' * 32))
        self.assertNotIn(IDS['settled'][:8], label)
        key_file = self.out.parent / 'key'
        key = gm.load_key(key_file)
        self.assertEqual((len(key), gm.load_key(key_file)), (32, key))
        self.assertEqual(stat.S_IMODE(key_file.stat().st_mode), 0o666 if os.name == 'nt' else 0o600)
        self.save(standard())
        keyed = json.loads(self.cli('--key-file', str(key_file)))
        self.assertIn(gm.pseudonym(IDS['settled'], key), keyed['groups'])
        self.assertNotIn(label, keyed['groups'])
        key_file.write_bytes(b'short')
        self.assertIn('invalid_key', self.cli('--key-file', str(key_file), status=2))

    def test_damaged_snapshots_fail_closed(self):
        good = standard()
        duplicate_port = config(group('settled', 8901), group('held', 8901))
        bad_group = config(dict(group('settled', 8901), limit_bytes=-1))
        stray_reservation = config(group('settled', 8901), reserved=(IDS['held'],))
        for raw in ('{', json.dumps(dict(good, schema=2)), json.dumps(duplicate_port), json.dumps(bad_group),
                    json.dumps(stray_reservation), '{"schema": 1, "schema": 1, "groups": []}', '\xff'):
            with self.subTest(raw=raw[:30]):
                self.save(None, raw=raw)
                data = gm.sample(self.home)
                self.assertEqual((data['snapshot'], data['configured'], data['groups']), ('corrupt', None, {}))
                types, samples = parse_prometheus(gm.render_prometheus(data))
                self.assertNotIn('proxy_workbench_group_configured', samples)
                self.assertIn(({'state': 'corrupt'}, 1.0), samples['proxy_workbench_group_snapshot_state'])
        target = self.home / 'elsewhere.json'
        target.write_text(json.dumps(good), encoding='utf-8')
        (self.home / group_ports.CONFIG).unlink()
        (self.home / group_ports.CONFIG).symlink_to(target)
        self.assertEqual(gm.sample(self.home)['snapshot'], 'corrupt')
        (self.home / group_ports.CONFIG).unlink()
        self.save(good)
        with patch.object(gm, 'MAX_CONFIG_BYTES', 64):
            self.assertEqual(gm.sample(self.home)['snapshot'], 'corrupt')

    def test_absent_and_unavailable_snapshots(self):
        data = gm.sample(self.home)
        self.assertEqual((data['snapshot'], data['configured'], data['reservations_open']), ('absent', 0, 0))
        missing = self.home / 'missing'
        data = gm.sample(missing)
        self.assertEqual((data['snapshot'], data['configured']), ('unavailable', None))
        log = io.StringIO()
        with redirect_stdout(log):
            self.assertEqual(gm.main(['--data', str(missing)]), 2)
        self.assertEqual(json.loads(log.getvalue())['snapshot'], 'unavailable')

    def test_history_is_a_bounded_private_time_series(self):
        self.save(standard())
        history = self.out.parent / 'history.jsonl'
        settled, held = gm.pseudonym(IDS['settled']), gm.pseudonym(IDS['held'])
        for step, used in enumerate((250_000, 260_000, 270_000, 280_000)):
            doc = standard()
            doc['groups'][0]['used_bytes'] = used
            self.save(doc)
            gm.append_history(history, gm.sample(self.home, now=NOW + 60 * step), keep=3)
        self.assertEqual(stat.S_IMODE(history.stat().st_mode), 0o666 if os.name == 'nt' else 0o600)
        with history.open('a', encoding='utf-8') as stream:
            stream.write('not json\n{"schema": 1}\n')
        samples = gm.read_history(history)
        self.assertEqual(gm.series(samples, 'used_bytes', settled),
                         [(NOW + 60, 260_000), (NOW + 120, 270_000), (NOW + 180, 280_000)])
        self.assertEqual(gm.series(samples, 'used_bytes', held),
                         [(t, None) for t in (NOW + 60, NOW + 120, NOW + 180)])
        self.assertEqual(gm.series(samples, 'used_bytes_lower_bound', held)[-1], (NOW + 180, 100_000))
        self.assertEqual(gm.series(samples, 'configured')[-1], (NOW + 180, 5))
        # A same-second sample replaces the earlier one; damaged lines are dropped on rewrite.
        self.save(config())
        self.assertEqual(gm.append_history(history, gm.sample(self.home, now=NOW + 180), keep=3), 3)
        samples = gm.read_history(history)
        self.assertEqual(gm.series(samples, 'configured'), [(NOW + 60, 5), (NOW + 120, 5), (NOW + 180, 0)])
        self.assertEqual(gm.series(samples, 'used_bytes', settled)[-1], (NOW + 180, None))
        self.assertClean(history.read_text(encoding='utf-8'))

    def test_write_command_replaces_files_and_extends_history(self):
        self.save(standard())
        log = self.cli('--write', str(self.out), '--keep', '5')
        self.assertEqual(json.loads(log), dict(result='written', snapshot='ok', configured=5, history=1))
        self.cli('--write', str(self.out))
        self.assertEqual(sorted(path.name for path in self.out.iterdir()),
                         sorted([*gm.OUTPUT_FILES.values(), gm.HISTORY_FILE]))
        for name in gm.OUTPUT_FILES.values():
            self.assertClean((self.out / name).read_text(encoding='utf-8'))
            self.assertEqual(stat.S_IMODE((self.out / name).stat().st_mode), 0o666 if os.name == 'nt' else 0o644)
        parse_prometheus((self.out / gm.OUTPUT_FILES['prometheus']).read_text(encoding='utf-8'))
        self.assertEqual(len(gm.read_history(self.out / gm.HISTORY_FILE)), 1)  # Same second.
        self.assertIn('invalid_output', self.cli('--write', str(self.home), status=2))
        self.assertIn('invalid_arguments', self.cli('--keep', '0', status=2))

    def generated(self):
        """Real output of every Prometheus generator in the project, on synthetic inputs."""
        self.save(standard())
        text = gm.render_prometheus(gm.sample(self.home))
        summary = dict(schema=1, state='healthy', available=12, minimum=1, published_at=NOW - 600,
                       age_seconds=600, max_age_seconds=86400, generated_at=NOW)
        text += home_metrics.render_prometheus(summary)
        stats = gateway_stats.GatewayStats(clock=lambda: NOW)
        exchange = stats.begin('forward')
        exchange.transfer('bytes_up', 10)
        exchange.transfer('bytes_down', 20)
        exchange.finish('error')
        pool = SimpleNamespace(lock=threading.Lock(), active={'a': 1},
                               stats=dict(connections=3, retries=1, rejected=0))
        text += stats.prometheus(pool).decode('ascii')
        return parse_prometheus(text)

    def test_dashboard_expressions_evaluate_against_generated_metrics(self):
        types, samples = self.generated()
        evaluate = Evaluator(types, samples)
        dashboard = json.loads(DASHBOARD.read_text(encoding='utf-8'))
        targets = [(panel['title'], target) for panel in dashboard['panels'] for target in panel.get('targets', [])]
        self.assertGreater(len(targets), 10)
        referenced = set()
        for title, target in targets:
            with self.subTest(panel=title, expr=target['expr']):
                result = evaluate(target['expr'])
                self.assertTrue(result, 'expression yields nothing on the synthetic set')
                referenced.update(re.findall(r'proxy_workbench_[a-z_]+', target['expr']))
                for label in re.findall(r'\{\{([a-z_]+)\}\}', target['legendFormat']):
                    self.assertTrue(all(label in labels for labels, _ in result), label)
        # Exactly one state is current, and the ratio pairs each group with its own limit.
        self.assertEqual(evaluate('proxy_workbench_group_snapshot_state == 1'), [({'state': 'ok'}, 1.0)])
        ratio = {labels['group']: value for labels, value in
                 evaluate('proxy_workbench_group_used_bytes / proxy_workbench_group_limit_bytes')}
        self.assertEqual(ratio[gm.pseudonym(IDS['settled'])], 0.25)
        self.assertNotIn(gm.pseudonym(IDS['held']), ratio)
        group_families = {name for name in samples if name.startswith(gm.PREFIX)}
        self.assertLessEqual({'proxy_workbench_group_used_bytes', 'proxy_workbench_group_remaining_bytes',
                              'proxy_workbench_group_used_bytes_lower_bound'}, referenced & group_families)

    def test_dashboard_is_portable_and_plain(self):
        raw = DASHBOARD.read_text(encoding='utf-8')
        dashboard = json.loads(raw)
        self.assertIsNone(dashboard['id'])
        self.assertIsNone(dashboard['uid'])
        self.assertEqual([item['name'] for item in dashboard['templating']['list']], ['datasource'])
        for pattern in (r'"color', r'#[0-9a-fA-F]{3,8}\b', r'https?://', r'base64', r'"image',
                        r'"url"', r'"__inputs"', r'"gnetId"', r'"job"', r'instance', r'"thresholds"'):
            self.assertNotRegex(raw, pattern)

        def datasources(node):
            if isinstance(node, dict):
                if 'datasource' in node and isinstance(node['datasource'], dict):
                    yield node['datasource']
                for value in node.values():
                    yield from datasources(value)
            elif isinstance(node, list):
                for value in node:
                    yield from datasources(value)
        self.assertEqual({json.dumps(item, sort_keys=True) for item in datasources(dashboard)},
                         {json.dumps({'type': 'prometheus', 'uid': '${datasource}'}, sort_keys=True)})
        for panel in dashboard['panels']:
            if panel['type'] != 'row':
                self.assertEqual(panel['fieldConfig']['defaults']['noValue'], 'unknown', panel['title'])
        self.assertClean(raw)

    def test_no_sockets_or_child_processes(self):
        self.save(standard())
        with patch('socket.socket', side_effect=AssertionError('socket opened')), \
                patch('subprocess.Popen', side_effect=AssertionError('process started')):
            self.cli('--write', str(self.out))
            gm.sample(self.home)

    def test_a_full_disk_leaves_no_empty_key_behind(self):
        path, fdopen = self.home / 'pseudonym.key', os.fdopen

        @contextmanager
        def full(handle, mode):
            with fdopen(handle, mode):
                raise OSError(errno.ENOSPC, 'disk full')
            yield

        with patch.object(gm.os, 'fdopen', full), self.assertRaises(OSError):
            gm.load_key(path)
        self.assertFalse(path.exists())
        self.assertEqual(gm.load_key(path), path.read_bytes())


if __name__ == '__main__':
    unittest.main()
