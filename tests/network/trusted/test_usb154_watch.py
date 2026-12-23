"""One GSM watch session. Synthetic devices, a guarded loopback TLS service only."""
from http.client import HTTPException
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.network.trusted import modems_port as port, modems_watch as watch
from proxy_workbench.network.trusted import networks_linux as linux
from proxy_workbench.vpn.exits import VpnError
from tests.network.trusted import test_modems236 as group
from tests.network.trusted import test_modems245 as recovery


CHECK = [*group.preflight.CHECK, '--watch-profile']
START = [*group.START, '--watch-profile']


class Watch(unittest.TestCase):
    event = recovery.Recovery.event
    trigger = recovery.Recovery.trigger

    def setUp(self):
        self.case = c = group.Group()
        self.addCleanup(c.doCleanups)
        c.setUp()

        def reader(obj):
            vars(obj).update(vars(linux._Reader()))

        c.enterContext(patch.object(watch.ProfileReader, '__init__', reader))
        self.version = c.enterContext(patch.object(watch, '_bus', return_value=2))
        for n, dev in c.devices.items():
            dev.update(Sim=f'/org/freedesktop/ModemManager1/SIM/{n}', SimIdentifier='89' + str(n) * 17,
                       Connection=linux.nm._ROOT + f'/Settings/{n}')
        self.old = {slot: spec['review'] for slot, spec in c.specs.items()}
        with patch.object(port, '_bound', side_effect=lambda route: socket.socket()):
            rows = c.check(args=CHECK)
        for row in rows:
            c.specs[str(row['slot'])].update(review=row['review'], resume_seconds=3)

    def start(self):
        with patch.object(group, 'START', START):
            return self.case.run_group()

    def reactivate(self, generation):
        c = self.case
        before = c.devices[1]['ActiveConnection']
        after = linux.nm._ROOT + f'/ActiveConnection/{generation}1'
        c.devices[1]['ActiveConnection'] = after
        if before in c.active:
            c.active.remove(before)
        c.active.append(after)
        c.primary = c.devices[2]['ActiveConnection']

    def finish(self, second):
        c = self.case
        c.fetch(c.session(*second))
        c.devices[2]['Apn'] = 'other.invalid'
        with self.assertRaises((OSError, HTTPException)):
            c.fetch(c.session(*second))
        c.stopped(2, 'mobile_profile_mismatch', second[0])
        self.assertEqual(c.events.get(timeout=4), 3)

    def test_explicit_mode_window_and_own_reviews_required(self):
        c = self.case
        with patch.object(port, '_bound', side_effect=AssertionError):
            for args in (['modems', '--watch-profile'], [*group.fixture.arguments(), '--watch-profile']):
                self.assertEqual(c.rejected(c.data, args), 'invalid_arguments')
            self.assertEqual(c.rejected(c.data, START[:-2] + START[-1:]), 'confirmation_required')
            self.assertEqual(c.rejected(c.data), 'mobile_path_mismatch')
            with patch.dict(c.specs['1'], review=self.old['1']):
                self.assertEqual(c.rejected(c.data, START), 'mobile_path_mismatch')
            with patch.dict(c.specs['1']):
                del c.specs['1']['resume_seconds']
                self.assertEqual(c.rejected(c.data, START), 'invalid_mobile_service')
            self.reactivate(2)
            self.assertEqual(c.rejected(c.data, START), 'mobile_path_mismatch')

    def test_missing_sim_and_changed_sim_or_settings_at_preflight(self):
        c = self.case
        reviews = {k: spec['review'] for k, spec in c.specs.items()}
        for change, code in ((dict(Sim='/'), 'mobile_sim_unavailable'),
                             (dict(SimIdentifier=''), 'mobile_sim_unavailable'),
                             (dict(SimIdentifier='89' + '3' * 17), 'mobile_path_mismatch'),
                             (dict(Connection=linux.nm._ROOT + '/Settings/21'), 'mobile_path_mismatch')):
            with (patch.dict(c.devices[1], change),
                  patch.object(port, '_bound', side_effect=lambda route: socket.socket()) as bind):
                one, two = c.check(dict(c.pin, reviews=reviews), args=CHECK, status=3)
                self.assertEqual(one['reason'], code)
                self.assertTrue(two['matched'])
                self.assertEqual(bind.call_count, 1)
                self.assertNotIn(c.devices[1]['SimIdentifier'] or 'SimIdentifier', str(one))
                self.assertNotIn('/SIM/', str(two))
                self.assertNotIn('review', one)

    def test_only_activation_and_kernel_index_may_change_during_recovery(self):
        c = self.case
        address = c.pin['address']
        original = port._route(1, address, watch=True)

        def recover():
            return port._route(1, address, original, watch=True, recovering=True)

        with patch.object(socket, 'if_nametoindex', return_value=95):
            with self.assertRaises(VpnError):
                recover()
            self.reactivate(4)
            self.assertEqual(recover().index, 95)
        for obj, change in (
                (c.devices[1], dict(DeviceId='8' * 40, DeviceIdentifier='8' * 40)),
                (c.devices[1], dict(Uuid=c.devices[2]['Uuid'])),
                (c.devices[1], dict(OperatorCode='10008')),
                (c.devices[1], dict(Apn='different.invalid')),
                (c.rows['wwan1'][0], dict(prefsrc='10.1.1.3')),
                (c.rows['wwan1'][0], dict(gateway='10.1.1.1')),
                (c.rows['wwan1'][0], dict(table=64))):
            with patch.dict(obj, change), self.assertRaises(VpnError) as caught:
                recover()
            self.assertEqual(caught.exception.code, 'mobile_profile_mismatch' if obj is c.devices[1]
                             else 'mobile_path_mismatch')
        self.version.return_value = 3
        with self.assertRaises(VpnError) as caught:
            recover()
        self.assertEqual(caught.exception.code, 'mobile_profile_mismatch')

    def test_repeated_loss_old_clients_dead_original_budget_and_other_tls_intact(self):
        c = self.case
        c.specs['1']['max_bytes'] = 16384
        first, second = self.start()
        other = c.session(*second)
        c.fetch(other)
        sock = other.sock
        used = 0
        for n in (1, 2):
            left = c.session(*first)
            c.fetch(left)
            with socket.create_connection((group.LOCAL, first[0]), timeout=2) as pending:
                pending.sendall(b'CONNECT ')
                if n == 1:
                    c.primary = c.active[1]
                    c.active.remove(c.devices[1]['ActiveConnection'])
                else:
                    self.reactivate(n)  # a complete down/up between polls
                paused = self.trigger(first)
                self.assertGreater(paused['used_bytes'], used)
                used = paused['used_bytes']
                self.assertFalse(left.sock.recv(1))
                self.assertFalse(pending.recv(1))
            with socket.create_connection((group.LOCAL, first[0]), timeout=1) as refused:
                self.assertFalse(refused.recv(1))
            if n == 1:
                self.reactivate(n)
            else:
                self.assertEqual(paused['reason'], 'mobile_activation_changed')
            c.fetch(other)
            self.assertIs(other.sock, sock)
            resumed = self.event('resumed', first[0])
            self.assertTrue(resumed['reactivated'])
            self.assertEqual(resumed['used_bytes'], used)
            with self.assertRaisesRegex(OSError, '407'):
                c.fetch(c.session(first[0], second[1]))
        # Close each completed tunnel before the next connection. The test
        # must hit the byte ceiling, not the four-client admission limit.
        for _ in range(24):
            try:
                client = c.session(*first)
                try:
                    c.fetch(client)
                finally:
                    client.close()
            except (OSError, HTTPException):
                break
        self.assertEqual(c.stopped(1, 'traffic_limit', first[0]), 16384)
        self.finish(second)

    def test_missing_ppp_gateway_waits_for_exact_route_on_same_activation(self):
        c = self.case
        first, second = self.start()
        row = c.rows['wwan1'][0]
        gateway = row.pop('gateway')
        paused = self.trigger(first)
        self.assertEqual(paused['reason'], 'mobile_path_mismatch')
        self.assertFalse(c.dials)
        row['gateway'] = gateway
        resumed = self.event('resumed', first[0])
        self.assertIs(resumed['reactivated'], False)
        self.assertEqual(resumed['used_bytes'], paused['used_bytes'])
        c.fetch(c.session(*first))
        c.devices[1]['Apn'] = 'other.invalid'
        with self.assertRaises((OSError, HTTPException)):
            c.fetch(c.session(*first))
        c.stopped(1, 'mobile_profile_mismatch', first[0])
        self.finish(second)

    def test_change_during_fresh_bind_cannot_pass_recovery(self):
        c = self.case
        first, second = self.start()
        c.devices[1]['Ip4Connectivity'] = 1
        self.trigger(first)

        def swap(route):
            c.devices[1]['SimIdentifier'] = '89' + '3' * 17
            return socket.socket()

        port._bound.side_effect = swap
        self.reactivate(3)
        c.devices[1]['Ip4Connectivity'] = 4
        self.assertEqual(c.stopped(1, 'mobile_sim_mismatch', first[0]), 0)
        self.assertFalse(c.dials)
        self.finish(second)

    def test_sim_unavailable_does_not_refresh_timeout(self):
        c = self.case
        c.specs['1']['resume_seconds'] = 2
        first, second = self.start()
        c.devices[1]['Sim'] = '/'
        self.assertEqual(self.trigger(first)['reason'], 'mobile_sim_unavailable')
        self.reactivate(3)
        port._bound.reset_mock()
        self.assertEqual(c.stopped(1, 'mobile_resume_timeout', first[0]), 0)
        port._bound.assert_not_called()
        self.finish(second)
