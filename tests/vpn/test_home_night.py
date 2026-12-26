"""Local-only night totals for the whole-home gateway."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import io
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import jobs
from proxy_workbench.vpn import container
from proxy_workbench.vpn.home import night


DEVICE = '192.168.1.50'
OTHER = '192.168.1.60'
SITE = 'video.example'


def _flow(ident, *, device=DEVICE, host=SITE, dest='198.51.100.10', up=0, down=0, kind='HTTP'):
    return dict(
        id=ident,
        upload=up,
        download=down,
        metadata=dict(type=kind, sourceIP=device, host=host, destinationIP=dest),
    )


def _uuid(number):
    return f'{number:08x}-0000-0000-0000-000000000000'


class NightWindowTests(unittest.TestCase):
    def test_disabled_by_default_and_requires_both_flags(self):
        when = datetime(2026, 1, 2, 2, 0)
        for tracker in (
            night.Night(now=lambda: when),
            night.Night(gateway=True, enabled=False, now=lambda: when),
            night.Night(gateway=False, enabled=True, now=lambda: when),
        ):
            self.assertFalse(tracker.enabled)
            self.assertFalse(tracker.active())
            tracker.transfer(DEVICE, SITE, up=100, down=200)
            tracker.sample([_flow(_uuid(1), up=10, down=20)], lambda _: True)
            self.assertEqual(tracker.view(), dict(full=False, rows=[]))

    def test_night_window_records_day_preserves_and_date_or_keep_clears(self):
        state = dict(now=datetime(2026, 1, 2, 0, 5), tick=100.0)
        tracker = night.Night(gateway=True, enabled=True, now=lambda: state['now'], clock=lambda: state['tick'])

        self.assertTrue(tracker.active())
        tracker.transfer(DEVICE, SITE, up=10, down=25)
        state['now'] = datetime(2026, 1, 2, 5, 59)
        tracker.transfer(DEVICE, SITE, up=5, down=15)
        self.assertEqual(tracker.view(), dict(full=False, rows=[[DEVICE, SITE, 15, 40]]))

        # Daytime ignores new traffic but keeps the morning totals for viewing.
        state['now'] = datetime(2026, 1, 2, 6, 0)
        self.assertFalse(tracker.active())
        tracker.transfer(DEVICE, SITE, up=999, down=999)
        self.assertEqual(tracker.view(), dict(full=False, rows=[[DEVICE, SITE, 15, 40]]))

        # Next calendar day clears everything.
        state['now'] = datetime(2026, 1, 3, 0, 1)
        self.assertEqual(tracker.view(), dict(full=False, rows=[]))

        # Monotonic retention limit clears even on the same calendar date.
        tracker.transfer(DEVICE, SITE, up=7, down=9)
        tracker.full = True
        state['tick'] += night.KEEP
        view = tracker.view()
        self.assertEqual(view, dict(full=False, rows=[]))
        self.assertFalse(tracker.full)

    def test_transfer_validates_inputs_saturates_and_caps_entries(self):
        when = datetime(2026, 1, 2, 3, 0)
        tracker = night.Night(gateway=True, enabled=True, now=lambda: when)

        # Invalid devices.
        for bad_dev in ('8.8.8.8', '127.0.0.1', 'not-an-ip', '::1', None, 123):
            tracker.transfer(bad_dev, SITE, up=10, down=10)
        # Invalid targets.
        for bad_host in ('fe80::1%en0', 'printer.local', 'localhost', '127.1', 'a' * 254, '', None):
            tracker.transfer(DEVICE, bad_host, up=10, down=10)
        # Invalid byte counts.
        for bad_bytes in (-1, True, False, '5', night._MAX + 1, None):
            tracker.transfer(DEVICE, SITE, up=bad_bytes, down=0)
            tracker.transfer(DEVICE, SITE, up=0, down=bad_bytes)
        tracker.transfer(DEVICE, SITE, up=0, down=0)
        self.assertEqual(tracker.view(), dict(full=False, rows=[]))

        # Saturation at _MAX.
        tracker.transfer(DEVICE, SITE, up=night._MAX, down=night._MAX - 5)
        tracker.transfer(DEVICE, SITE, up=10, down=20)
        self.assertEqual(tracker.view()['rows'], [[DEVICE, SITE, night._MAX, night._MAX]])

        # Cap at LIMIT (512); full becomes True while existing keys still accumulate.
        tracker = night.Night(gateway=True, enabled=True, now=lambda: when)
        for index in range(night.LIMIT):
            tracker.transfer(DEVICE, f's{index}.example', up=1, down=2)
        self.assertFalse(tracker.view()['full'])
        tracker.transfer(DEVICE, 'overflow.example', up=1, down=2)
        self.assertTrue(tracker.view()['full'])
        self.assertEqual(len(tracker.view()['rows']), night.LIMIT)
        tracker.transfer(DEVICE, 's0.example', up=4, down=8)
        rows = {(dev, host): (up, down) for dev, host, up, down in tracker.view()['rows']}
        self.assertEqual(rows[DEVICE, 's0.example'], (5, 10))
        self.assertNotIn((DEVICE, 'overflow.example'), rows)

    def test_sample_deltas_filters_fallbacks_and_limits(self):
        state = dict(now=datetime(2026, 1, 2, 1, 0))
        tracker = night.Night(gateway=True, enabled=True, now=lambda: state['now'])
        allowed = lambda ip: ip == DEVICE

        # Non-list input is ignored.
        tracker.sample('bad', allowed)

        # First sample baselines active flows without billing pre-existing bytes.
        first = [
            _flow(_uuid(1), up=100, down=500),
            _flow(_uuid(2), host='', dest='203.0.113.5', up=10, down=20),
            _flow(_uuid(3), kind='Inner', up=50, down=50),
            _flow(_uuid(4), device=OTHER, up=50, down=50),
            _flow('not-a-uuid', up=50, down=50),
            _flow(_uuid(5), host='printer.local', up=50, down=50),
            _flow(_uuid(1), up=999, down=999),  # duplicate ID ignored
            'not-a-dict',
        ]
        tracker.sample(first, allowed)
        self.assertEqual(tracker.view(), dict(full=False, rows=[]))

        # Second sample bills only positive deltas on unchanged (device, destination).
        second = [
            _flow(_uuid(1), up=140, down=560),   # +40 up, +60 down
            _flow(_uuid(2), host='', dest='203.0.113.5', up=15, down=50),  # +5 up, +30 down
            _flow(_uuid(6), up=10, down=20),     # new flow: baseline only
        ]
        tracker.sample(second, allowed)
        rows = {(dev, host): (up, down) for dev, host, up, down in tracker.view()['rows']}
        self.assertEqual(rows, {
            (DEVICE, SITE): (40, 60),
            (DEVICE, '203.0.113.5'): (5, 30),
        })

        # Counter reset or destination/device change never bills.
        third = [
            _flow(_uuid(1), up=5, down=5),
            _flow(_uuid(2), host='other.example', up=99, down=99),
            _flow(_uuid(6), device=OTHER, up=99, down=99),
        ]
        tracker.sample(third, lambda _: True)
        rows = {(dev, host): (up, down) for dev, host, up, down in tracker.view()['rows']}
        self.assertEqual(rows, {
            (DEVICE, SITE): (40, 60),
            (DEVICE, '203.0.113.5'): (5, 30),
        })

        # FLOWS cap sets full=True.
        many = [_flow(_uuid(i), up=1, down=1) for i in range(night.FLOWS + 1)]
        tracker.sample(many, allowed)
        self.assertTrue(tracker.view()['full'])

        # Daytime clears _flows while preserving recorded rows.
        state['now'] = datetime(2026, 1, 2, 7, 0)
        tracker.sample([_flow(_uuid(1), up=500, down=500)], allowed)
        self.assertEqual(tracker._flows, {})

    def test_close_clears_state_and_disables(self):
        when = datetime(2026, 1, 2, 2, 0)
        tracker = night.Night(gateway=True, enabled=True, now=lambda: when)
        tracker.transfer(DEVICE, SITE, up=10, down=20)
        tracker.sample([_flow(_uuid(1), up=1, down=2)], lambda _: True)
        tracker.full = True
        tracker.close()
        self.assertFalse(tracker.enabled)
        self.assertFalse(tracker.full)
        self.assertEqual(tracker._flows, {})
        self.assertEqual(tracker.view(), dict(full=False, rows=[]))


class ReportTests(unittest.TestCase):
    def test_report_formatting_ru_and_en(self):
        view = dict(full=True, rows=[
            [OTHER, 'b.example', 1, 50],
            [DEVICE, 'z.example', 2, 100],
            [DEVICE, 'a.example', 3, 100],
            [DEVICE, 'small.example', 4, 10],
        ])
        with mock.patch('proxy_workbench.base.i18n.LANG', 'en'):
            en = night.report(view)
            self.assertIn('Device  Received (bytes)  Sent (bytes)  Destination', en)
            self.assertIn('Limit reached. Only part of the traffic is shown.', en)
            lines = en.splitlines()
            self.assertEqual(lines[1], f'{DEVICE}  100  3  a.example')
            self.assertEqual(lines[2], f'{DEVICE}  100  2  z.example')
            self.assertEqual(lines[3], f'{DEVICE}  10  4  small.example')
            self.assertEqual(lines[4], f'{OTHER}  50  1  b.example')
            empty_en = night.report(dict(full=False, rows=[]))
            self.assertIn('No data yet for midnight to 06:00.', empty_en)
            self.assertNotIn('Limit reached', empty_en)
        with mock.patch('proxy_workbench.base.i18n.LANG', 'ru'):
            ru = night.report(dict(full=False, rows=[]))
            self.assertIn('Устройство  Получено (байт)  Отправлено (байт)  Куда', ru)
            self.assertIn('С полуночи до 06:00 пока нет данных.', ru)

    def test_report_rejects_invalid_views(self):
        bad_views = [
            None,
            [],
            dict(full=False, rows='bad'),
            dict(full='yes', rows=[]),
            dict(full=False, rows=[[DEVICE, f's{i}.example', 1, 1] for i in range(night.LIMIT + 1)]),
            dict(full=False, rows=[[DEVICE, SITE, 1]]),
            dict(full=False, rows=[['8.8.8.8', SITE, 1, 1]]),
            dict(full=False, rows=[[DEVICE, 'VIDEO.EXAMPLE', 1, 1]]),
            dict(full=False, rows=[[DEVICE, 'printer.local', 1, 1]]),
            dict(full=False, rows=[[DEVICE, SITE, True, 1]]),
            dict(full=False, rows=[[DEVICE, SITE, 1, -5]]),
        ]
        for bad in bad_views:
            with self.subTest(bad=type(bad).__name__), self.assertRaises(ValueError):
                night.report(bad)


class WatchGatewayAndCliTests(unittest.IsolatedAsyncioTestCase):
    async def test_watch_handles_night_errors_non_dict_and_day(self):
        core = SimpleNamespace(controller=SimpleNamespace(_object=mock.Mock()))
        service = SimpleNamespace(connection=SimpleNamespace(session=SimpleNamespace(_core=core)))
        tracker = mock.Mock()
        tracker.active.side_effect = [True, True, True, False]
        core.controller._object.side_effect = [
            dict(connections=[_flow(_uuid(1))]),
            'not-a-dict',
            UnblockError('boom'),
        ]
        stop_after = [None, None, None, asyncio.CancelledError()]
        with mock.patch.object(asyncio, 'sleep', side_effect=stop_after):
            with self.assertRaises(asyncio.CancelledError):
                await night._watch(service, tracker, lambda _: True)
        self.assertEqual(tracker.sample.call_count, 2)
        self.assertEqual(tracker.sample.call_args_list[0].args[0], [_flow(_uuid(1))])
        self.assertEqual(tracker.sample.call_args_list[1].args[0], [])

    def test_gateway_registers_action_filters_allowed_and_cleans_up(self):
        env = dict(PW_NET_SUBNET='192.168.1.0/24', PW_VPN_DEVICES='192.168.1.50')
        captured = {}

        def fake_run(data, got_env, *, service_factory, page_port):
            captured['page_port'] = page_port
            svc = service_factory(data, extra={}, control=True)
            svc.home = object()
            captured['view'] = jobs.ACTIONS['home.night'].call(svc)
            svc.home = None
            with self.assertRaises(UnblockError):
                jobs.ACTIONS['home.night'].call(svc)
            return 0

        fake_service = mock.Mock()
        def close_coro(coro):
            captured['coro'] = coro
            coro.close()
        fake_service.loop.submit.side_effect = close_coro

        with mock.patch.object(container, 'Service', return_value=fake_service), \
                mock.patch.object(container, '_run_gateway', side_effect=fake_run):
            self.assertEqual(night._gateway('/tmp/data', env), 0)

        self.assertEqual(captured['page_port'], container.PAGE_PORT)
        self.assertEqual(captured['view'], dict(full=False, rows=[]))
        self.assertNotIn('home.night', jobs.ACTIONS)

        # Verify allowed predicate enforces both subnet and wall CIDRs.
        allowed_holder = {}
        def capture_service(data, extra=None, control=False):
            svc = mock.Mock()
            def grab(coro):
                allowed_holder['allowed'] = coro.cr_frame.f_locals['allowed']
                coro.close()
            svc.loop.submit.side_effect = grab
            return svc

        with mock.patch.object(container, 'Service', side_effect=capture_service), \
                mock.patch.object(container, '_run_gateway', side_effect=lambda d, e, service_factory, page_port: (service_factory(d), 0)[1]):
            night._gateway('/tmp/data', env)
        allowed = allowed_holder['allowed']
        self.assertTrue(allowed('192.168.1.50'))
        self.assertFalse(allowed('192.168.1.60'))
        self.assertFalse(allowed('10.0.0.5'))

    def test_main_cli_guards_show_and_gateway(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(night.main(['--help']), 0)
            self.assertEqual(night.main(['bogus']), 2)

        # Non-linux / non-docker / non-gateway are rejected.
        with redirect_stderr(err), mock.patch.object(night.sys, 'platform', 'darwin'):
            self.assertEqual(night.main(['show']), 1)

        with redirect_stderr(err), mock.patch.object(night.sys, 'platform', 'linux'), \
                mock.patch.object(night.Path, 'exists', return_value=False):
            self.assertEqual(night.main(['show']), 1)

        with redirect_stderr(err), mock.patch.object(night.sys, 'platform', 'linux'), \
                mock.patch.object(night.Path, 'exists', return_value=True), \
                mock.patch.object(container, 'mode_of', return_value='proxy'):
            self.assertEqual(night.main(['show']), 1)

        # show rejects ok=False and prints valid report on ok=True.
        with redirect_stderr(err), mock.patch.object(night.sys, 'platform', 'linux'), \
                mock.patch.object(night.Path, 'exists', return_value=True), \
                mock.patch.object(container, 'mode_of', return_value='gateway'), \
                mock.patch('proxy_workbench.base.paths.default_data', return_value=night.Path('/tmp/d')), \
                mock.patch('proxy_workbench.unblock.service.service.ask', return_value=dict(ok=False, full=False, rows=[])):
            self.assertEqual(night.main(['show']), 1)

        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(night.sys, 'platform', 'linux'), \
                mock.patch.object(night.Path, 'exists', return_value=True), \
                mock.patch.object(container, 'mode_of', return_value='gateway'), \
                mock.patch('proxy_workbench.base.paths.default_data', return_value=night.Path('/tmp/d')), \
                mock.patch('proxy_workbench.unblock.service.service.ask',
                           return_value=dict(ok=True, full=False, rows=[[DEVICE, SITE, 10, 20]])):
            self.assertEqual(night.main(['show']), 0)
        self.assertIn(SITE, out.getvalue())

        # --gateway prepares working folder and runs _gateway.
        with mock.patch.object(night.sys, 'platform', 'linux'), \
                mock.patch.object(night.Path, 'exists', return_value=True), \
                mock.patch.object(container, 'mode_of', return_value='gateway'), \
                mock.patch('proxy_workbench.base.paths.default_data', return_value=night.Path('/tmp/d')), \
                mock.patch.object(container, 'working_folder') as wf, \
                mock.patch.object(night, '_gateway', return_value=0) as gw:
            self.assertEqual(night.main(['--gateway']), 0)
            wf.assert_called_once()
            gw.assert_called_once()


if __name__ == '__main__':
    unittest.main()
