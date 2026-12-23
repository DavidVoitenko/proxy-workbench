"""Private group checks against synthetic NM/MM data. Only a loopback listener is real."""
import io
import json
import socket
import unittest
from unittest.mock import MagicMock, patch

from proxy_workbench import __main__
from proxy_workbench.network import trusted_modems_port as port, trusted_networks_linux as linux
from tests.network import test_modems230 as fixture


CHECK = ['modems', '--preflight', '1', '2', '--confirm-owned-service']


class Preflight(unittest.TestCase):
    field = fixture.Modems.field
    route = fixture.Modems.route

    def setUp(self):
        fixture.Modems.setUp(self)
        self.pin = {k: self.service[k] for k in ('host', 'address')}
        self.enterContext(patch.object(socket, 'SO_BINDTODEVICE', 25, create=True))

    def cli(self, args, data):
        stream = io.StringIO(json.dumps(data)) if isinstance(data, dict) else data
        output = io.StringIO()
        with patch('sys.stdin', stream), patch('sys.stdout', output):
            code = __main__.main(['trusted-networks', *args])
        for value in (*self.service.values(), 'wwan', '10.0.', 'private.invalid', '/sys/devices/'):
            self.assertNotIn(value, output.getvalue())
        events = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertTrue(events and all(event['applied'] is False for event in events))
        return code, events

    def check(self, data=None, *, args=CHECK, status=0):
        code, (event,) = self.cli(args, self.pin if data is None else data)
        self.assertEqual(code, status, event)
        self.assertEqual(event['state'], 'preflight')
        self.assertIs(event['ready'], status == 0)
        return event['slots']

    def sock(self, n):
        sock = MagicMock()
        sock.getsockopt.return_value = f'wwan{n}\0'.encode()
        sock.getsockname.return_value = (f'10.0.{n}.2', 53001)
        sock.__exit__.side_effect = lambda *args: sock.close()
        return sock

    def reviews(self):
        one, two = self.sock(1), self.sock(2)
        with patch.object(socket, 'socket', side_effect=[one, two]):
            rows = self.check()
        self.assertEqual([r['slot'] for r in rows], [1, 2])
        for row, sock in zip(rows, (one, two)):
            n = row['slot']
            self.assertTrue(row['route'] and row['binding'] and row['ready'])
            self.assertIsNone(row['matched'])
            sock.setsockopt.assert_called_once_with(socket.SOL_SOCKET, 25, f'wwan{n}\0'.encode())
            sock.bind.assert_called_once_with((f'10.0.{n}.2', 0))
            sock.connect.assert_not_called()
            sock.listen.assert_not_called()
            sock.close.assert_called_once()
        return {str(r['slot']): r['review'] for r in rows}

    def test_primary_and_secondary_checked_without_dial_or_listener(self):
        with (patch.object(socket, 'getaddrinfo', side_effect=AssertionError),
              patch.object(port.asyncio, 'start_server', side_effect=AssertionError)):
            reviews = self.reviews()
            self.assertNotEqual(reviews['1'], reviews['2'])
            self.assertNotEqual(reviews, self.reviews())
            with patch.object(socket, 'socket', side_effect=[self.sock(1), self.sock(2)]):
                rows = self.check(dict(self.pin, reviews=reviews), args=CHECK + ['--require-review'])
            self.assertTrue(all(r['matched'] and r['binding'] and 'review' not in r for r in rows))

    def test_failure_in_one_slot_does_not_mask_the_next(self):
        args = ['modems', '--preflight', '3', '1', '2', '--confirm-owned-service']
        sock = self.sock(1)
        sock.setsockopt.side_effect = PermissionError('private.invalid')
        with patch.object(socket, 'socket', side_effect=[sock, self.sock(2)]):
            missing, denied, good = self.check(args=args, status=3)
        self.assertEqual(missing['reason'], 'mobile_profile_missing')
        self.assertIsNone(missing['binding'])
        self.assertTrue(denied['route'])
        self.assertFalse(denied['binding'])
        self.assertEqual(denied['reason'], 'mobile_bind_unavailable')
        self.assertNotIn('review', denied)
        sock.close.assert_called_once()
        self.assertTrue(good['ready'])
        self.rows['wwan1'] *= 2
        with patch.object(socket, 'socket', side_effect=[self.sock(2)]):
            bad, good = self.check(status=3)
        self.assertFalse(bad['route'])
        self.assertIsNone(bad['binding'])
        self.assertTrue(good['ready'])

    def test_changed_or_missing_review_cannot_be_replaced_silently(self):
        reviews = self.reviews()
        for first, reason in (({}, 'invalid_mobile_review'), ({'1': None}, 'invalid_mobile_review'),
                              ({'1': reviews['2']}, 'mobile_path_mismatch')):
            with patch.object(socket, 'socket', side_effect=[self.sock(2)]):
                bad, good = self.check(dict(self.pin, reviews={**first, '2': reviews['2']}), status=3)
            self.assertEqual(bad['reason'], reason)
            self.assertFalse(bad['matched'])
            self.assertNotIn('review', bad)
            self.assertTrue(good['matched'])
        with (patch.dict(self.rows['wwan1'][0], gateway='10.0.1.5'),
              patch.object(socket, 'socket', side_effect=[self.sock(2)])):
            bad, good = self.check(dict(self.pin, reviews=reviews), status=3)
        self.assertEqual(bad['reason'], 'mobile_path_mismatch')
        self.assertTrue(good['ready'])

    def test_hotplug_never_counts_the_same_link_twice(self):
        same = port._route(1, self.pin['address'])
        with (patch.object(port, '_route', return_value=same),
              patch.object(socket, 'socket', side_effect=[self.sock(1), self.sock(1)])):
            rows = self.check(status=3)
        self.assertTrue(all(not row['ready'] and 'review' not in row for row in rows))

    def test_private_input_explicit_confirmation_and_unambiguous_modes(self):
        tty = io.StringIO(json.dumps(self.pin))
        tty.isatty = lambda: True
        duplicate = io.StringIO(json.dumps(self.pin)[:-1] + ', "host":"files.example.test"}')
        with patch.object(linux, '_Reader', side_effect=AssertionError):
            for args in (CHECK[:-1], CHECK + ['--select', '1'], CHECK + ['--gateway', '8080'],
                         CHECK + ['--diagnostic-port', '0'], CHECK + ['--seconds', '60'],
                         CHECK + ['--require-review'], CHECK[:2] + ['2', '2', CHECK[-1]],
                         CHECK[:2] + ['65', CHECK[-1]]):
                self.assertEqual(self.cli(args, self.pin)[0], 3)
            for data in (tty, duplicate, self.service, dict(self.pin, host='127.0.0.1'),
                         dict(self.pin, address='10.0.0.5'), dict(self.pin, reviews={'3': 'x'})):
                self.assertEqual(self.cli(CHECK, data)[0], 3)

    def test_reviewed_listener_refuses_retarget_before_binding(self):
        reviews = self.reviews()
        args = fixture.arguments(1, seconds=1) + ['--require-review']
        data = dict(self.service, review=reviews['1'])
        with patch.object(port, '_bound', side_effect=AssertionError):
            for invalid in (self.service, dict(data, host='other.example.test'), dict(data, review=reviews['2'])):
                self.assertEqual(self.cli(args, invalid)[0], 3)
            self.active.pop(0)
            self.primary = self.active[0]
            code, (event,) = self.cli(args, data)
            self.assertEqual((code, event['reason']), (3, 'mobile_path_mismatch'))
        with patch.object(socket, 'socket', side_effect=[self.sock(2)]):
            row, = self.check(args=['modems', '--preflight', '1', '--confirm-owned-service'])
        with patch.object(port, '_bound', side_effect=lambda route: socket.socket()):
            code, events = self.cli(args, dict(self.service, review=row['review']))
        self.assertEqual(code, 0)
        self.assertEqual([event['state'] for event in events], ['listening', 'stopped'])
        self.assertEqual(events[0]['host'], '127.0.0.1')
