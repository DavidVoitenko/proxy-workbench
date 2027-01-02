"""Tests for passive 'There is a faster server' watcher in runtime_spare.py."""
from __future__ import annotations

from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import runtime_spare


class _FakeSpare(runtime_spare.Spare):
    def __init__(self, *, options=None, metered=False, chosen=None, sealed=(), spares=(), measured=None, udp_busy=False):
        self._lock = __import__('threading').RLock()
        self._core = SimpleNamespace(controller=SimpleNamespace(datagrams=lambda: {}))
        self._state = 'on'
        self._epoch = 1
        self._reloads = 0
        self._current = 'Cur'
        self._options = options or SimpleNamespace(strategy='auto', game_mode=False, chain=(), pairs=(), proving='')
        self._metered = metered
        self._chosen = chosen
        self._sealed = set(sealed)
        self._spares = list(spares)
        self._measured = dict(measured or {})
        self._measure_calls = 0
        self._udp = udp_busy
        self._nodes = {
            'Cur': SimpleNamespace(key='a' * 64, name='Cur', source='personal', server='1.1.1.1'),
            **{n.name: n for n in self._spares},
        }
        self._forget_doubts()

    def _node(self, name):
        return self._nodes.get(name)

    def _sealed_keys(self):
        return set(self._sealed)

    def _manual(self):
        return getattr(self._options, 'strategy', 'auto') == 'manual' and bool(self._chosen)

    def _others(self, name):
        return {n.name: n for n in self._spares}

    def permitted(self, node, options):
        return True

    def _udp_busy(self, core):
        return self._udp

    def _measure_faster_spares(self, spares):
        self._measure_calls += 1
        return {n.key: self._measured.get(n.key, 0) for n in spares}


class FasterServerTests(unittest.TestCase):
    def _spare_node(self, ch, name):
        return SimpleNamespace(key=ch * 64, name=name, source='personal', server='2.2.2.2', kind='vless', security='tls', options={})

    def test_throttled_server_offers_once_and_dismiss_hides(self):
        s1 = self._spare_node('b', 'FastOne')
        s2 = self._spare_node('c', 'SlowOne')
        obj = _FakeSpare(spares=[s1, s2], measured={s1.key: 10000, s2.key: 1500})
        # Run synchronously inside test by executing target directly.
        with mock.patch.object(runtime_spare, 'FASTER_HOLD', 3), \
                mock.patch('proxy_workbench.unblock.connection.runtime_spare.threading.Thread') as thread_cls:
            captured = []
            thread_cls.side_effect = lambda target, args, **kw: SimpleNamespace(start=lambda: captured.append((target, args)))
            for _ in range(3):
                obj._watch_download(obj._core, 125_000)  # 1 Mbit/s
            self.assertEqual(len(captured), 1)
            target, args = captured[0]
            with mock.patch('proxy_workbench.unblock.connection.runtime_spare.proven', return_value=True):
                target(*args)
            offer = obj.faster_offer()
            self.assertIsNotNone(offer)
            self.assertEqual(offer['id'], s1.key[:16])
            self.assertEqual(offer['spare_kbps'], 10000)
            # Does not re-trigger a second time for the same server.
            for _ in range(5):
                obj._watch_download(obj._core, 125_000)
            self.assertEqual(len(captured), 1)
            # Dismiss hides it cleanly.
            obj.dismiss_faster()
            self.assertIsNone(obj.faster_offer())

    def test_slow_own_internet_no_offer(self):
        s1 = self._spare_node('b', 'AlsoSlow')
        obj = _FakeSpare(spares=[s1], measured={s1.key: 1200})  # Only ~1.2 Mbit/s spare
        with mock.patch('proxy_workbench.unblock.connection.runtime_spare.proven', return_value=True):
            obj._check_faster_spares(obj._core, obj._reloads, obj._node('Cur'), 1000)
        self.assertEqual(obj._measure_calls, 1)
        self.assertIsNone(obj.faster_offer())

    def test_reloads_drops_offer_but_epoch_bump_keeps_it(self):
        s1 = self._spare_node('b', 'FastOne')

        class EpochBumpSpare(_FakeSpare):
            def _measure_faster_spares(self, spares):
                self._measure_calls += 1
                self._epoch += 2  # Mirrors Session.beside()
                return {n.key: self._measured.get(n.key, 0) for n in spares}

        keep_obj = EpochBumpSpare(spares=[s1], measured={s1.key: 10000})
        with mock.patch('proxy_workbench.unblock.connection.runtime_spare.proven', return_value=True):
            keep_obj._check_faster_spares(keep_obj._core, keep_obj._reloads, keep_obj._node('Cur'), 1000)
        self.assertIsNotNone(keep_obj.faster_offer())

        class ReloadBumpSpare(_FakeSpare):
            def _measure_faster_spares(self, spares):
                self._measure_calls += 1
                self._reloads += 1
                return {n.key: self._measured.get(n.key, 0) for n in spares}

        drop_obj = ReloadBumpSpare(spares=[s1], measured={s1.key: 10000})
        with mock.patch('proxy_workbench.unblock.connection.runtime_spare.proven', return_value=True):
            drop_obj._check_faster_spares(drop_obj._core, drop_obj._reloads, drop_obj._node('Cur'), 1000)
        self.assertIsNone(drop_obj.faster_offer())

    def test_suppression_gates(self):
        s1 = self._spare_node('b', 'Fast')
        # Positive control: same harness with no gate active must produce an offer.
        control = _FakeSpare(spares=[s1], measured={s1.key: 15000})
        with mock.patch('proxy_workbench.unblock.connection.runtime_spare.proven', return_value=True):
            control._check_faster_spares(control._core, control._reloads, control._node('Cur'), 1000)
        self.assertEqual(control._measure_calls, 1)
        self.assertIsNotNone(control.faster_offer())
        cases = [
            dict(name='game_mode', kwargs=dict(options=SimpleNamespace(strategy='auto', game_mode=True, chain=(), pairs=(), proving=''))),
            dict(name='pinned', kwargs=dict(options=SimpleNamespace(strategy='manual', game_mode=False, chain=(), pairs=(), proving=''), chosen='a' * 64)),
            dict(name='metered', kwargs=dict(metered=True)),
            dict(name='chain', kwargs=dict(options=SimpleNamespace(strategy='auto', game_mode=False, chain=('x',), pairs=(), proving=''))),
            dict(name='pairs', kwargs=dict(options=SimpleNamespace(strategy='auto', game_mode=False, chain=(), pairs=('x:y',), proving=''))),
            dict(name='sealed', kwargs=dict(sealed=('a' * 64,))),
            dict(name='udp_busy', kwargs=dict(udp_busy=True)),
        ]
        for case in cases:
            with self.subTest(gate=case['name']):
                obj = _FakeSpare(spares=[s1], measured={s1.key: 15000}, **case['kwargs'])
                with mock.patch('proxy_workbench.unblock.connection.runtime_spare.proven', return_value=True):
                    obj._check_faster_spares(obj._core, obj._reloads, obj._node('Cur'), 1000)
                self.assertEqual(obj._measure_calls, 0)
                self.assertIsNone(obj.faster_offer())

    def test_purpose_ranks_orders_others_without_breaking_permissions(self):
        s1 = self._spare_node('b', 'Unranked')
        s2 = self._spare_node('c', 'Ranked')
        obj = _FakeSpare(spares=[s1, s2])
        obj._groups = {runtime_spare.OPEN: SimpleNamespace(members=('Unranked', 'Ranked'))}
        obj._named = {'Cur': obj._node('Cur'), 'Unranked': s1, 'Ranked': s2}
        obj._health = {
            s1.key: SimpleNamespace(ok=True, code=None, delay=20),
            s2.key: SimpleNamespace(ok=True, code=None, delay=40),
        }
        obj._ordered = lambda: False
        obj._purpose_ranks = {s2.key[:16]: 1}
        # Call real Spare._others
        ordered = list(runtime_spare.Spare._others(obj, 'Cur').keys())
        self.assertEqual(ordered[0], 'Ranked')


if __name__ == '__main__':
    unittest.main()
