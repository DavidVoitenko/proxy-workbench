"""Packet attribution in the disposable-machine check, without a network or administrator rights."""
from contextlib import nullcontext
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging/native_checks'), *sys.path]):
    import device_vpn as check


class CaptureTests(unittest.TestCase):
    def test_scenarios_do_not_borrow_the_next_packet_check(self):
        from proxy_workbench.unblock.connection import elevated

        seen = []
        sniffer = Mock()
        sniffer.check.side_effect = seen.append
        parts = dict(faulthandler=Mock(), tempfile=Mock(TemporaryDirectory=lambda **kwargs: nullcontext('folder')),
                     split_tun=Mock(prepare_core=lambda *a: (None, (None, None, None))),
                     names_like_networkmanager=nullcontext, observe=dict, reaches_outside=lambda: True,
                     Exit=lambda *a: nullcontext(), Server=Mock(), nodes=lambda *a: [], limited=nullcontext,
                     Sniffer=lambda: nullcontext(sniffer), pushed_routes=lambda: nullcontext(True),
                     restored=Mock(), sys=SimpleNamespace(platform='linux', executable='python'),
                     os=Mock(stat=Mock(return_value=SimpleNamespace(st_ino=123))),
                     disposable=lambda platforms: seen.append(('disposable', platforms)), say=Mock(),
                     subprocess=Mock(run=Mock(side_effect=lambda *a, **k: seen.append('linux_rules'))))
        for scenario in ('connection', 'lists', 'stopped_pages', 'local_helper', 'killed_application',
                         'killed_administrator', 'way_in', 'pushed_routes', 'kill_switch'):
            parts['check_' + scenario] = lambda *a, name=scenario: seen.append(name)
        with patch.dict(vars(check), parts), patch.object(elevated, 'administrator', return_value=True), \
                patch.object(elevated, 'available', return_value=dict(platform=elevated.PLATFORM, how='direct')):
            check.run()
        parts['subprocess'].run.assert_called_once_with(
            ['unshare', '--net', '--', 'python', '-B', str(Path(check.__file__).resolve()), '--linux-rules', '123'],
            check=True, timeout=60)
        self.assertEqual(seen, [
            ('disposable', ('linux',)), 'linux_rules',
            'connection', 'packets_after_connection', 'lists',  # Each list checks its own packets below.
            'stopped_pages', 'packets_after_stopped_pages', 'local_helper', 'packets_of_local_helper',
            'killed_application', 'packets_of_killed_application', 'killed_administrator',
            'packets_of_killed_administrator', 'way_in', 'packets_of_way_in', 'pushed_routes',
            'packets_after_pushed_routes', 'kill_switch', 'packets_after_kill_switch'])

    def test_lists_check_the_first_name_and_packets_before_the_next_session(self):
        events = []
        sniffer = Mock()
        sniffer.check.side_effect = events.append
        parts = dict(local_bypass=lambda: nullcontext(7890), session=lambda *a, **k: nullcontext(),
                     begin=lambda *a, **k: events.append(k['desync_port']), reply=lambda *a: events.append('reply'),
                     source=lambda target: '198.18.0.1', reaches_outside=lambda address: True,
                     restored=lambda *a: events.append('restored'), say=lambda text: None)
        with patch.dict(vars(check), parts), patch.object(check.socket, 'gethostbyname',
                                                          lambda name: events.append(name) or '198.18.0.7'):
            check.check_lists(None, [SimpleNamespace(name='a')], None, None, None, sniffer)
        self.assertEqual(events, [
            None, 'core.' + check.SERVICE, 'reply', 'packets_of_lists_core', 'restored',
            7890, 'bypass.' + check.SERVICE, 'reply', 'packets_of_lists_bypass', 'restored'])

    def test_mixed_case_name_in_capture_fails_its_own_scenario(self):
        sniffer = check.Sniffer()
        sniffer.active, sniffer._thread = True, Mock()
        line = f'IP 192.168.64.2.59910 > 192.168.64.1.53: 7048+ A? {check.SERVICE.upper()}.\n'
        sniffer._tool = SimpleNamespace(stdout=io.BytesIO(line.encode() * 40))
        sniffer._mac()
        with patch.object(check.time, 'sleep'), self.assertRaises(check.CheckFailed) as failed:
            sniffer.check('packets_of_lists_core')
        self.assertEqual(failed.exception.code, 'packets_of_lists_core')
        self.assertEqual(failed.exception.detail.splitlines(), [line.strip()] * 20)
        sniffer._thread.is_alive.return_value = False
        with patch.object(check.time, 'sleep'), self.assertRaises(check.CheckFailed) as failed:
            sniffer.check('packets_after_connection')
        self.assertEqual(failed.exception.code, 'capture_stopped')
