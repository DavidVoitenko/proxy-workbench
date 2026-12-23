"""Saved group exports use synthetic files only, with even loopback sockets blocked."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import browser_groups as browser, group_ports
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.support.offline_guard import offline_network


class BrowserGroupsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected socket')))
        self.enterContext(patch.object(group_ports.gateway, 'Background', side_effect=AssertionError('listener')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.data.mkdir()
        self.path = self.data / group_ports.CONFIG
        self.out = self.home / 'browser.json'
        self.first = dict(id='a' * 16, name='Private group', country='DE', port=8901, protocol='socks4',
                          max_latency=250, tag='Private tag', pool_id='Private pool', selection=['e' * 16],
                          limit_bytes=512, used_bytes=13, period='day', period_start=0, spent_until=0,
                          target_id='b' * 64, route_policy=dict(schema=1, rules=[
                              dict(match='private.example', action='allow')]))
        self.second = dict(self.first, id='c' * 16, port=8902, country='', protocol='socks5')
        self.ids = [self.first['id']]
        self.args = ['--data', str(self.data), '--id', self.first['id']]
        self.config = dict(schema=1, groups=[self.first, self.second], reserved=[self.first['id']])
        self.save(self.config)

    def save(self, config):
        self.path.write_text(json.dumps(config), encoding='utf-8')

    def manager(self):
        manager = group_ports.GroupPorts(self.data)
        self.addCleanup(manager.close)
        return manager

    def cli(self, *args, error=None):
        out, err = io.StringIO(), io.StringIO()
        status = browser.main(args, stdout=out, stderr=err)
        if error is not None:
            self.assertEqual(status, 2)
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
            return
        self.assertEqual(status, 0, err.getvalue())
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue())

    def test_preview_and_export_match_extension_contract_no_side_effects(self):
        original = self.path.read_bytes()
        before = set(self.home.rglob('*'))
        with patch.object(group_ports.GroupPorts, 'status', side_effect=AssertionError('checkpoint')):
            plan = self.cli('preview', *self.args)
        self.assertEqual(set(self.home.rglob('*')), before)
        self.assertEqual(set(plan), {'confirm', 'document'})
        self.assertRegex(plan['confirm'], r'^[0-9a-f]{64}$')
        expected = dict(schema='proxy-workbench-browser-groups/1', groups=[
            dict(id=self.first['id'], name='Local 8901', country='DE', host='127.0.0.1',
                 port=8901, scheme='http', exit_ip=None)])
        self.assertEqual(plan['document'], expected)
        args = ['export', *self.args, '--confirm', plan['confirm'], '--out', str(self.out)]
        report = self.cli(*args)
        payload = self.out.read_bytes()
        self.assertEqual(json.loads(payload.decode('utf-8')), expected)
        self.assertEqual(report, dict(groups=1, sha256=hashlib.sha256(payload).hexdigest()))
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.out.stat().st_mode), 0o600)
        self.cli(*args, error='output_exists')
        self.assertEqual(self.out.read_bytes(), payload)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(set(self.home.rglob('*')), before | {self.out})

    def test_gui_uses_real_manager_and_only_the_selected_bindings(self):
        self.path.unlink()
        manager = self.manager()
        self.assertEqual(browser.selections(manager), [])
        for port in (1, 65535):
            manager.action(dict(action='save', name='Private', port=port))
        with patch.object(manager, 'status', side_effect=AssertionError('checkpoint')):
            choices = browser.selections(manager)
            self.assertEqual([item['port'] for item in choices], [1, 65535])
            self.assertTrue(all(set(item) == {'id', 'port', 'revision'} for item in choices))
            self.assertEqual(browser.selection(manager, choices[0]['id']), choices[0])
            result = browser.document(manager, choices[::-1])
            self.assertEqual([item['port'] for item in result['groups']], [65535, 1])
            self.assertEqual(browser.document(manager, choices[1:]),
                             browser.preview(self.data, [choices[1]['id']])['document'])
            self.assertEqual(manager._listeners, {})
        manager.close()
        with self.assertRaisesRegex(browser.BrowserGroupsError, 'invalid_config'):
            browser.document(manager, choices)

    def test_rejects_modified_deleted_and_foreign_gui_selections(self):
        manager = self.manager()
        first, second = browser.selections(manager)
        for selection in (None, {}, [], [None], [first, first], [dict(first, token='private')],
                          [dict(first, id=[])], [dict(first, id=second['id'])], [dict(first, port=True)],
                          [dict(first, port=float(first['port']))], [dict(first, revision=None)],
                          [dict(first, port=8902)], [dict(first, revision='stale')]):
            with self.subTest(selection=selection), self.assertRaises(browser.BrowserGroupsError):
                browser.document(manager, selection)
        manager.action(dict(action='save', id=first['id'], tag='Changed'))
        with self.assertRaisesRegex(browser.BrowserGroupsError, 'stale_selection'):
            browser.document(manager, [first])
        self.assertEqual(browser.document(manager, [second])['groups'][0]['country'], '')
        manager.action(dict(action='delete', id=first['id']))
        with self.assertRaisesRegex(browser.BrowserGroupsError, 'unknown_group'):
            browser.document(manager, [first])
        self.save(self.config)  # External writer replaced the file under this manager.
        with self.assertRaisesRegex(browser.BrowserGroupsError, 'invalid_config'):
            browser.document(manager, [second])

    def test_confirmation_tracks_folder_order_settings_and_not_traffic(self):
        ids = self.ids + [self.second['id']]
        plan = browser.preview(self.data, ids)
        self.second['used_bytes'] += 2
        self.config['reserved'] = []
        self.save(self.config)
        self.assertEqual(browser.preview(self.data, ids), plan)
        other = self.home / 'other'
        other.mkdir()
        (other / self.path.name).write_bytes(self.path.read_bytes())
        for data, changed in ((other, ids), (self.data, ids[::-1]), (self.data, self.ids)):
            with self.assertRaisesRegex(browser.BrowserGroupsError, 'confirmation_required'):
                browser.export(data, changed, confirm=plan['confirm'], out=self.out)
        for change in (dict(port=1), dict(country='US'), dict(selection=None), dict(name='Updated'),
                       dict(route_policy=dict(schema=1, rules=[]))):
            self.save(dict(self.config, groups=[dict(self.first, **change), self.second]))
            with self.subTest(change=change), self.assertRaisesRegex(browser.BrowserGroupsError, 'confirmation_required'):
                browser.export(self.data, ids, confirm=plan['confirm'], out=self.out)
        self.assertFalse(self.out.exists())

    def test_cli_requires_explicit_selection_and_confirmation_and_redacts_values(self):
        self.cli('preview', '--data', str(self.data), error='invalid_arguments')
        self.cli('preview', *self.args, '--token', 'hidden', error='invalid_arguments')
        self.cli('preview', *self.args, '--id', self.ids[0], error='invalid_selection')
        self.cli('preview', *self.args, '--id', 'hidden', error='unknown_group')
        self.cli('export', *self.args, '--out', str(self.out), error='invalid_arguments')
        self.cli('export', *self.args, '--out', str(self.out), '--confirm', 'hidden', error='confirmation_required')
        self.assertFalse(self.out.exists())

    def test_malformed_snapshot_fails_closed_even_for_unselected_rows(self):
        invalid = [None, [], {}, dict(self.config, schema=True), dict(self.config, schema=1.0),
                   dict(self.config, auth='hidden'), dict(self.config, reserved=self.ids * 2),
                   dict(self.config, reserved=['1' * 16]), dict(self.config, reserved=[{}])]
        for change in (dict(id=self.first['id']), dict(port=self.first['port']), dict(country='de'),
                       dict(port=True), dict(port=0), dict(port=65536), dict(selection=['hidden']),
                       dict(period_start=1), dict(host='127.0.0.1'), dict(exit_ip=None),
                       dict(route_policy=dict(schema=1, rules=[dict(match='example.org', action='allow', key='x')]))):
            invalid.append(dict(self.config, groups=[self.first, dict(self.second, **change)]))
        for config in invalid:
            self.save(config)
            self.cli('preview', *self.args, error='invalid_config')
        for raw in (b'\xff', b'[]', b'{' + b'[' * 5000, b'{"schema":1,"schema":1,"groups":[]}',
                    json.dumps(self.config).replace('"port": 8901', '"port": NaN, "port": 8901').encode()):
            self.path.write_bytes(raw)
            self.cli('preview', *self.args, error='invalid_config')
        self.save(dict(self.config, token='hidden'))
        with self.assertRaisesRegex(browser.BrowserGroupsError, 'invalid_config'):
            browser.selections(self.manager())
        self.save(self.config)
        with patch.object(browser, 'MAX_CONFIG_BYTES', self.path.stat().st_size - 1):
            self.cli('preview', *self.args, error='invalid_config')

    def test_exact_import_group_limit_applies_to_selection_only(self):
        groups = [dict(self.first, id=f'{i:016x}', port=i) for i in range(1, 202)]
        self.save(dict(schema=1, groups=groups))
        ids = [row['id'] for row in groups]
        manager = self.manager()
        selected = browser.selections(manager)
        self.assertEqual(len(selected), 201)
        with self.assertRaisesRegex(browser.BrowserGroupsError, 'invalid_selection'):
            browser.document(manager, selected)
        with self.assertRaisesRegex(browser.BrowserGroupsError, 'invalid_selection'):
            browser.preview(self.data, ids)
        doc = browser.document(manager, selected[1:])
        self.assertEqual(len(doc['groups']), 200)
        self.assertLessEqual(len(json.dumps(doc).encode()), 262144)

    @unittest.skipUnless(os.name == 'posix', 'POSIX links and FIFOs')
    def test_links_and_non_regular_files_refused(self):
        plan = browser.preview(self.data, self.ids)
        link = self.home / 'alias'
        link.symlink_to(self.data, target_is_directory=True)
        self.out.symlink_to(self.home / 'missing')
        for out in (link / 'out.json', self.out, self.path, '//invalid/path'):
            with self.assertRaises(browser.BrowserGroupsError):
                browser.export(self.data, self.ids, confirm=plan['confirm'], out=out)
        self.assertFalse((self.data / 'out.json').exists())
        self.assertFalse((self.home / 'missing').exists())
        with self.assertRaisesRegex(browser.BrowserGroupsError, 'invalid_config'):
            browser.preview(link, self.ids)
        original = self.path.rename(self.home / 'source')
        self.path.symlink_to(original)
        self.cli('preview', *self.args, error='invalid_config')
        self.path.unlink()
        os.link(original, self.path)
        self.cli('preview', *self.args, error='invalid_config')
        self.path.unlink()
        os.mkfifo(self.path)
        self.cli('preview', *self.args, error='invalid_config')

    def test_recheck_before_publish_rejects_stale_preview_and_existing_destination(self):
        confirm = browser.preview(self.data, self.ids)['confirm']
        original = workspace_transfer._write_exclusive

        def write_then_edit(*args):
            original(*args)
            self.save(dict(self.config, groups=[dict(self.first, port=9999)]))

        with patch.object(workspace_transfer, '_write_exclusive', write_then_edit):
            with self.assertRaisesRegex(browser.BrowserGroupsError, 'confirmation_required'):
                browser.export(self.data, self.ids, confirm=confirm, out=self.out)
        self.assertEqual(set(self.home.iterdir()), {self.data})
        self.save(self.config)

        def write_then_create(*args):
            original(*args)
            self.out.write_bytes(b'other writer')

        with patch.object(workspace_transfer, '_write_exclusive', write_then_create):
            with self.assertRaisesRegex(browser.BrowserGroupsError, 'output_exists'):
                browser.export(self.data, self.ids, confirm=confirm, out=self.out)
        self.assertEqual(self.out.read_bytes(), b'other writer')
        self.assertEqual(set(self.home.iterdir()), {self.data, self.out})


class MeasuredExitTests(unittest.TestCase):
    """Use real publication, manager and pool logic with an inert listener."""

    def setUp(self):
        from types import SimpleNamespace
        from tests.gateway import test_group_target_filter as fixtures

        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected socket')))
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.manager = group_ports.GroupPorts(self.data)
        self.addCleanup(self.manager.close)
        self.a, self.b = [fixtures.measured(f'http://192.0.2.{i}:8080') for i in (1, 2)]
        self.publish = lambda *rows: fixtures.publish(self.data, list(rows))
        for row in (self.a, self.b):
            row.update(exit_ip='11.0.1.9', anonymity=dict(level='elite', signals=[], exit_ip='11.0.1.9',
                                                         checked_at=row['checked_at'] + 5))
        other = dict(self.b, country='US', exit_ip='11.0.1.10',
                     anonymity=dict(self.b['anonymity'], exit_ip='11.0.1.10'))
        self.publish(self.a, other)

        def inert(data, host, port, lan, pool_factory, traffic_budget):
            listener = SimpleNamespace(listen_host=host, port=port, lan=lan, running=True,
                                       gateway=SimpleNamespace(pool=pool_factory(), traffic_budget=traffic_budget))
            listener.thread = SimpleNamespace(is_alive=lambda: listener.running)
            listener.server = SimpleNamespace(is_serving=lambda: listener.running)
            listener.close = lambda: setattr(listener, 'running', False)
            return listener

        self.enterContext(patch.object(group_ports.gateway, 'Background', inert))
        self.id = self.manager.action(dict(action='save', name='Private', port=8901, country='DE'))['groups'][0]['id']
        self.power('start')
        self.selected = browser.selections(self.manager)

    def power(self, action):
        self.manager.action(dict(id=self.id, action=action))

    def result(self, **kwargs):
        return browser.document(self.manager, self.selected, **kwargs)['groups'][0]['exit_ip']

    def test_explicit_measurement_only_current_group_and_utc_judge_time(self):
        import time

        with patch.object(browser, '_exits', side_effect=AssertionError('implicit measurement')):
            self.assertIsNone(self.result())
            self.assertIsNone(browser.preview(self.data, [self.id])['document']['groups'][0]['exit_ip'])
        for value in (1, 'true', [], None):
            with self.assertRaises(browser.BrowserGroupsError):
                self.result(include_exit=value)
        self.assertEqual(self.result(include_exit=True), dict(
            address='11.0.1.9', confirmed=True, source='local_measurement',
            measured_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(self.a['anonymity']['checked_at']))))
        self.publish(self.a, self.b)
        self.assertEqual(self.result(include_exit=True)['address'], '11.0.1.9')
        (self.data / 'denylist.txt').write_text(self.a['proxy'] + '\n' + self.b['proxy'])
        self.assertIsNone(self.result(include_exit=True))

    def test_no_partial_or_inferred_exit_and_no_resting_member_shortcut(self):
        import time

        echo = self.b['anonymity']
        for address in ('11.0.1.10', '127.0.0.1', 'fc00::1', 'bad', '224.1.1.1', '::', '192.0.2.2'):
            changed = dict(self.b, exit_ip=address, anonymity=dict(echo, exit_ip=address))
            if address == '11.0.1.10':
                self.publish(self.a, changed)
                self.manager._listeners[self.id].gateway.pool.resting[self.b['proxy']] = time.monotonic() + 10
            else:
                self.manager._listeners[self.id].gateway.pool.resting.clear()
                self.publish(changed)
            with self.subTest(address=address):
                self.assertIsNone(self.result(include_exit=True))
        for change in (dict(anonymity=None), dict(anonymity=dict(echo, confirmed=False)),
                       dict(anonymity=dict(echo, judge_verified=False)), dict(time_state='expired'),
                       dict(anonymity=dict(echo, level='transparent', signals=['real_ip'])),
                       dict(anonymity=dict(echo, checked_at=time.time()+300)),
                       dict(anonymity=dict(echo, checked_at=None)), dict(anonymity=dict(echo, signals=['via'])),
                       dict(exit_ip='11.0.1.10'), dict(profile_revision=True), dict(network_id='different'),
                       dict(endpoint_id='f'*16), dict(confirmed=False), dict(admitted=False),
                       dict(ttl_backfilled=True), dict(last_observation_state='preserved')):
            with self.subTest(change=change):
                self.publish(self.a, dict(self.b, **change))
                self.assertIsNone(self.result(include_exit=True))

    def test_swap_during_read_restarted_or_stopped_listener(self):
        read = browser._evidence

        def swap(*args):
            result = read(*args)
            self.publish(self.b)
            return result

        with patch.object(browser, '_evidence', swap):
            self.assertIsNone(self.result(include_exit=True))
        self.power('stop')
        self.power('start')
        with self.assertRaisesRegex(browser.BrowserGroupsError, 'stale_selection'):
            self.result(include_exit=True)
        self.power('stop')
        self.selected = browser.selections(self.manager)
        self.assertIsNone(self.result(include_exit=True))

    def test_corruption_legacy_and_expiry_withhold_exit(self):
        import time

        for change in (dict(valid_until=time.time()-1), dict(checked_at=time.time()+10), dict(valid_until=None)):
            self.publish(dict(self.a, **change))
            self.assertIsNone(self.result(include_exit=True))
        self.publish(self.a)
        root = self.data / 'exports'
        pointer = root / 'current.json'
        path = root / 'generations' / json.loads(pointer.read_text())['generation'] / 'ranked.json'
        path.write_bytes(path.read_bytes() + b' ')
        self.assertIsNone(self.result(include_exit=True))
        pointer.unlink()
        (root / 'ranked.json').write_text(json.dumps([self.a]))
        self.assertIsNone(self.result(include_exit=True))
