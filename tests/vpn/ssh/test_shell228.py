"""Operator-supplied VPS estimates through the offline SSH CLI and batch review."""

import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import localcontext
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.ssh import port_batch as ssh_port_batch, port_saved as ssh_port_saved
from tests.vpn.ssh import test_sshbatch212 as fixture
from tests.support.offline_guard import offline_network


def _item(**changes):
    return dict({'provider': 'Example', 'currency': 'USD', 'count': 2,
                 'monthly': '5', 'ip_monthly': '0.5', 'fees_monthly': '0.25',
                 'included_gb': '100', 'projected_gb': '105.5', 'extra_per_gb': '0.035'}, **changes)


def _save(path, *items):
    path.write_text(json.dumps({'schema': 'ssh-vps-quote/1', 'items': items}), encoding='utf-8')


class Estimate(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'rates.json'
        self.args = ['ssh-port', 'estimate', '--quote', str(self.path)]
        self.enterContext(patch.object(ssh_port_saved.Bookmarks, 'read', side_effect=AssertionError))
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError))

    def call(self, expected=0, args=None):
        out = StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            status = __main__.main(self.args if args is None else args)
        output = out.getvalue()
        self.assertEqual(status, expected, output)
        self.assertNotIn(str(self.path), output)
        self.assertNotIn('sensitive', output)
        row = json.loads(output)
        self.assertNotIn('confirm', row)
        return row

    def test_exact_capped_hourly_flat_and_mixed_currencies(self):
        capped = _item(hourly='0.01', hours='720')
        flat = _item(count=1, projected_gb='100')
        del flat['extra_per_gb']
        hourly = _item(hours='0.5', hourly='0.000000000001', ip_monthly='0', fees_monthly='0',
                       projected_gb='100.000000000001', extra_per_gb='0.000000000001', currency='EUR')
        del hourly['monthly']
        _save(self.path, capped, flat, hourly, _item(hourly='0.01', hours='10', projected_gb='0'))
        with localcontext(prec=3):
            cost = self.call()['monthly_cost']
        self.assertTrue(cost['complete'])
        self.assertEqual(cost['count'], 7)
        self.assertEqual(cost['items'][0]['per_vps'], {
            'compute': '5', 'ip': '0.5', 'fees': '0.25', 'extra_gb': '5.5', 'traffic': '0.1925', 'total': '5.9425'})
        self.assertEqual(cost['items'][0]['monthly_total'], '11.885')
        self.assertEqual(cost['items'][1]['per_vps']['traffic'], '0')
        self.assertEqual(cost['items'][3]['per_vps']['compute'], '0.1')
        self.assertEqual(cost['monthly_by_currency'], {'USD': '19.335', 'EUR': '0.000000000001000000000002'})

    def test_unknown_charges_are_never_zeroed(self):
        unknown = _item(hourly='0.01')
        for key in ('ip_monthly', 'fees_monthly', 'extra_per_gb'):
            del unknown[key]
        _save(self.path, _item(), unknown, _item(), _item(currency='EUR'),
              dict(provider='New', count=1, currency='GBP'))
        row = self.call(1)
        self.assertEqual(row['state'], 'incomplete')
        cost = row['monthly_cost']
        self.assertFalse(cost['complete'])
        self.assertEqual(cost['monthly_by_currency'], {'USD': None, 'EUR': '11.885', 'GBP': None})
        self.assertEqual(cost['items'][1]['missing'], ['ip_monthly', 'fees_monthly', 'hours', 'extra_per_gb'])
        self.assertIsNone(cost['items'][1]['per_vps']['compute'])
        self.assertIsNone(cost['items'][1]['monthly_total'])
        self.assertIn('monthly_or_hourly', cost['items'][-1]['missing'])

    def test_strict_bounded_local_input_and_no_echo(self):
        for value in ('-1', '.50', '1e10', 'NaN', 'Infinity', 1, 0.5, True, None, '1.0000000000001', '9' * 13):
            with self.subTest(value=value):
                _save(self.path, _item(monthly=value))
                self.assertEqual(self.call(2)['code'], 'invalid_quote_amount')
        for changes in (dict(count=0), dict(count=True), dict(count=10001), dict(currency='usd'),
                        dict(provider='https://sensitive.test'), dict(token='sensitive'),
                        dict(hours='1'), dict(hours='745', hourly='1')):
            _save(self.path, _item(**changes))
            self.assertTrue(self.call(2)['code'].startswith('invalid_quote'))
        for raw in (b'{}', b'{"items":[],"items":[]}', b'\xff', b' ' * 65537):
            self.path.write_bytes(raw)
            self.assertEqual(self.call(2)['code'], 'invalid_quote')
        _save(self.path, _item())
        self.assertEqual(self.call(2, self.args + self.args[2:])['code'], 'invalid_arguments')
        self.assertEqual(self.call(2, self.args + ['--confirm-owner'])['code'], 'invalid_arguments')
        for name in ('https://sensitive.test', '//sensitive/file', str(self.path.parent)):
            self.assertEqual(self.call(2, [*self.args[:-1], name])['code'], 'invalid_quote')


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class Batch(unittest.TestCase):
    call = fixture.Batch.call

    def setUp(self):
        fixture.Batch.setUp(self)
        self.path = self.home / 'rates.json'
        self.args = [*self.names, '--quote', str(self.path)]
        self.measure = self.enterContext(patch.object(ssh_port_batch, 'measure_all', side_effect=AssertionError))
        self.addCleanup(self.command.assert_not_called)

    def test_optional_quote_bound_even_when_totals_match(self):
        before = self.bookmarks.path.read_bytes()
        original = self.call(self.names)
        self.assertNotIn('monthly_cost', original)
        item = _item(count=1, profiles=self.names, projected_gb='0')
        _save(self.path, item)
        preview = self.call(self.args)
        self.assertEqual(preview['monthly_cost']['monthly_by_currency'], {'USD': '5.75'})
        approve = ['--confirm-owner', '--confirm', preview['confirm']]
        self.assertEqual(self.call([*self.names, *approve], 2)['code'], 'review_changed')
        self.assertEqual(self.call([*self.args, *approve[:-1], original['confirm']], 2)['code'], 'review_changed')
        _save(self.path, dict(item, extra_per_gb='1'))
        self.assertEqual(self.call([*self.args, *approve], 2)['code'], 'review_changed')
        self.measure.assert_not_called()
        _save(self.path, item)
        self.measure.side_effect = None
        self.measure.return_value = [{'profile': name, 'result': 'passed'} for name in self.names]
        report = self.call([*self.args, *approve])
        self.assertTrue(report['ok'])
        self.assertNotIn('monthly_cost', report)
        self.measure.assert_called_once()
        self.assertEqual(self.bookmarks.path.read_bytes(), before)

    def test_incomplete_or_unrelated_quote_refused_before_launch(self):
        for names in ([], self.names[:-1], self.names + ['other'], self.names + self.names):
            _save(self.path, _item(profiles=names))
            self.assertEqual(self.call(self.args, 2)['code'], 'quote_profiles')
        item = _item(profiles=self.names)
        del item['projected_gb']
        _save(self.path, item)
        row = self.call([*self.args, '--checkpoint', 'morning', '--exact'], 2)
        self.assertEqual(row['code'], 'incomplete_quote')
        self.assertEqual(row['monthly_cost']['items'][0]['missing'], ['projected_gb'])
        self.assertNotIn('confirm', row)
        self.assertFalse((self.home / 'ssh-batch-morning.json').exists())
        self.measure.assert_not_called()
