"""Held files and brief read errors must not wipe VPN state or end healthy sessions."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base import held
from proxy_workbench.vpn import distribution, preview
from proxy_workbench.vpn.clients import node_port
from proxy_workbench.vpn.devices import bundle as device_bundle
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.policy import profile_store
from proxy_workbench.vpn.sharing import server as sub_server, share
from proxy_workbench.vpn.ssh import port_saved
from proxy_workbench.vpn.wireguard import profile as wg_profile


class HeldVpn(unittest.TestCase):
    """Patch held.TRIES=3, PAUSE=0 so tests stay offline, fast and cross-platform."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        for patch in (
            mock.patch.object(held, 'TRIES', 3),
            mock.patch.object(held, 'PAUSE', 0),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    # -- Finding 6: Subscriptions.status, DeviceShare._watch, VpnPreview.revoke --

    def test_subscriptions_status_keeps_sealed_when_store_unavailable(self):
        subs = sub_server.Subscriptions.__new__(sub_server.Subscriptions)
        subs._lock = threading.Lock()
        subs._closed = False
        subs._server = None
        subs._refresh_reports = {}
        subs._https_only = set()
        subs._limited = lambda: False
        item = SimpleNamespace(grant_id='grt_' + 'a' * 24, sealed=(b'b', b'n', b'c'))
        subs._served = {b'tok': item}
        subs._store = mock.Mock()
        subs._store.status.side_effect = VpnError('store_unavailable')

        result = subs.status()
        self.assertEqual((result['store'], result['served']), ('unavailable', []))
        self.assertEqual(item.sealed, (b'b', b'n', b'c'))

        subs._store.status.side_effect = None
        subs._store.status.return_value = dict(
            grants=[dict(id=item.grant_id, state='revoked')], clock_rollback=False)
        self.assertEqual(subs.status()['store'], 'ok')
        self.assertIsNone(item.sealed)

    def test_device_share_watch_forgives_three_unavailable_ticks_and_acts_immediately_on_ok(self):
        grant_id = 'grt_' + 'b' * 24

        def make_share(statuses):
            owner = SimpleNamespace(
                _lock=threading.Lock(),
                _monotonic=lambda: 1.0,
                _served={},
                _https_only=set(),
                status=mock.Mock(side_effect=statuses),
                revoke=mock.Mock(),
            )
            instance = share.DeviceShare.__new__(share.DeviceShare)
            instance.owner = owner
            instance.settings = SimpleNamespace(context=mock.Mock())
            instance._stopping = threading.Event()
            instance._shared = {grant_id}
            instance._claims = {}
            instance._ledger = SimpleNamespace(sweep=lambda: (), revoke=mock.Mock())
            instance.phone = SimpleNamespace(sweep=mock.Mock(), forget=mock.Mock())
            instance._close_if_idle = mock.Mock(return_value=False)
            instance.close = mock.Mock()
            return instance, owner

        def run_ticks(instance, count):
            ticks = iter([False] * count + [True])
            stop = SimpleNamespace(wait=lambda _: next(ticks), is_set=lambda: False)
            instance._watch(stop)

        # Three consecutive unavailable ticks are forgiven.
        dev, owner = make_share([dict(store='unavailable', served=[])] * 3)
        run_ticks(dev, 3)
        self.assertEqual(dev._shared, {grant_id})
        owner.revoke.assert_not_called()

        # Fourth consecutive unavailable tick revokes.
        dev, owner = make_share([dict(store='unavailable', served=[])] * 4)
        run_ticks(dev, 4)
        self.assertEqual(dev._shared, set())
        owner.revoke.assert_called_once_with(grant_id)

        # Recovery resets the miss counter.
        dev, owner = make_share([
            dict(store='unavailable', served=[]),
            dict(store='unavailable', served=[]),
            dict(store='ok', served=[dict(grant=dict(id=grant_id))]),
            dict(store='unavailable', served=[]),
            dict(store='unavailable', served=[]),
        ])
        run_ticks(dev, 5)
        self.assertEqual(dev._shared, {grant_id})
        owner.revoke.assert_not_called()

        # Real withdrawal (store == 'ok', grant missing) revokes immediately on tick 1.
        dev, owner = make_share([dict(store='ok', served=[])])
        run_ticks(dev, 1)
        self.assertEqual(dev._shared, set())
        owner.revoke.assert_called_once_with(grant_id)

    def test_preview_revoke_does_not_close_when_store_unavailable(self):
        instance = preview.Preview.__new__(preview.Preview)
        instance.desk = SimpleNamespace(
            path=self.root / 'desk.sqlite3', running=False, sync=SimpleNamespace(busy=False))
        instance.subscriptions = mock.Mock()
        instance.subscriptions.status.return_value = dict(store='unavailable', served=[])
        instance.share = mock.Mock()
        instance.share.check_status.return_value = dict(state='idle')
        instance.restore = mock.Mock()
        instance._devices = mock.Mock(return_value=dict(ok=True))
        instance._now = lambda: 100.0
        new_server = mock.Mock()
        instance._new_server = new_server
        body = dict(action='revoke', id='grt_' + 'c' * 24, confirm=True)

        instance._action(body)
        instance.subscriptions.stop_idle_listener.assert_called_once()
        instance.share.close.assert_not_called()
        instance.subscriptions.close.assert_not_called()
        new_server.assert_not_called()

        instance.subscriptions.status.return_value = dict(store='ok', served=[])
        old_subs = instance.subscriptions
        instance._action(body)
        instance.share.close.assert_called_once()
        old_subs.close.assert_called_once()
        new_server.assert_called_once()

    def test_preview_revoke_stops_idle_listener_when_store_unavailable(self):
        from proxy_workbench.base.local_network import LocalHTTPServer
        from http.server import BaseHTTPRequestHandler

        class QuietHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

        def make_subs(served):
            subs = sub_server.Subscriptions.__new__(sub_server.Subscriptions)
            subs._lock = threading.Lock()
            subs._closed = False
            subs._refresh_reports = {}
            subs._https_only = set()
            subs._limited = lambda: False
            subs._served = served
            subs._store = mock.Mock()
            subs._store.status.side_effect = VpnError('store_unavailable')
            srv = LocalHTTPServer(('127.0.0.1', 0), QuietHandler)
            thread = threading.Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(lambda s=srv, t=thread: (s.shutdown(), s.server_close(), t.join(2)) if subs._server is s else None)
            subs._server = srv
            subs._thread = thread
            return subs

        def make_preview(subs):
            instance = preview.Preview.__new__(preview.Preview)
            instance.desk = SimpleNamespace(
                path=self.root / 'desk.sqlite3', running=False, sync=SimpleNamespace(busy=False))
            instance.subscriptions = subs
            instance.share = mock.Mock()
            instance.share.check_status.return_value = dict(state='idle')
            instance.restore = mock.Mock()
            instance._devices = mock.Mock(return_value=dict(ok=True))
            instance._now = lambda: 100.0
            instance._new_server = mock.Mock()
            return instance

        body = dict(action='revoke', id='grt_' + 'c' * 24, confirm=True)

        # Last device revoked (memory empty) while store is unavailable -> idle listener stops.
        empty_subs = make_subs({})
        pv_empty = make_preview(empty_subs)
        pv_empty._action(body)
        self.assertFalse(empty_subs.status()['listening'])
        pv_empty.share.close.assert_not_called()

        # Another device still served while store is unavailable -> listener stays up.
        other = SimpleNamespace(grant_id='grt_' + 'd' * 24, sealed=(b'b', b'n', b'c'))
        busy_subs = make_subs({b'tok': other})
        pv_busy = make_preview(busy_subs)
        pv_busy._action(body)
        self.assertTrue(busy_subs.status()['listening'])
        busy_subs._stop_listener()

    def test_preview_close_non_permanent_captures_interrupted_when_store_unavailable(self):
        gid = 'grt_' + 'e' * 24

        def make_preview(status_result):
            instance = preview.Preview.__new__(preview.Preview)
            instance.lock = threading.Lock()
            instance.closed = False
            instance._reviewed = {}
            instance._udp = {}
            instance._now = lambda: 100.0
            instance.desk = SimpleNamespace(path=self.root / 'desk.sqlite3')
            instance.subscriptions = mock.Mock()
            instance.subscriptions._lock = threading.Lock()
            instance.subscriptions._served = {b'tok': SimpleNamespace(grant_id=gid)}
            instance.subscriptions.status.return_value = status_result
            instance.delivery = mock.Mock()
            instance.delivery.state.return_value = dict(reason='network')
            instance.share = mock.Mock()
            instance.restore = mock.Mock()
            instance._new_server = mock.Mock()
            return instance

        from proxy_workbench.vpn import private_port

        # Store temporarily unavailable -> falls back to in-memory served grant IDs.
        pv_held = make_preview(dict(store='unavailable', served=[]))
        with mock.patch.object(private_port, 'interrupt'):
            pv_held.close(permanent=False)
        pv_held.restore.capture_interrupted.assert_called_once_with(
            reason='network', served_grant_ids=[gid])

        # Authoritative store readable and empty -> does not restore removed grants.
        pv_ok = make_preview(dict(store='ok', served=[]))
        with mock.patch.object(private_port, 'interrupt'):
            pv_ok.close(permanent=False)
        pv_ok.restore.capture_interrupted.assert_called_once_with(
            reason='network', served_grant_ids=[])

    # -- Finding 10: transfer._cleanup_stage, _publish_file, bundle._stage_directory --


    def test_bundle_stage_directory_verify_retries_open(self):
        stage = self.root / '.pwb-device-1'
        files = {'profile.conf': b'payload'}
        real_open = os.open
        hits = [1]

        def flaky_open(path, flags, *args, **kwargs):
            if str(path).endswith('profile.conf') and not (flags & (os.O_WRONLY | os.O_RDWR)) and hits[0]:
                hits[0] -= 1
                raise PermissionError(13, 'held')
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.object(os, 'open', flaky_open):
            with device_bundle._stage_directory(None, stage, files, {}) as (_, verify):
                verify()
        self.assertEqual(hits[0], 0)

        stage2 = self.root / '.pwb-device-2'
        with mock.patch.object(os, 'open', lambda p, f, *a, **kw: (
            (_ for _ in ()).throw(PermissionError(13, 'held'))
            if str(p).endswith('profile.conf') and not (f & (os.O_WRONLY | os.O_RDWR))
            else real_open(p, f, *a, **kw)
        )):
            with self.assertRaises(PermissionError):
                with device_bundle._stage_directory(None, stage2, files, {}) as (_, verify):
                    verify()
        self.assertFalse(stage2.exists())

    # -- Finding 15 & 21: windows.share_tls.read, distribution._read & _publish --


    def test_distribution_read_retries_open(self):
        path = self.root / 'data.bin'
        path.write_bytes(b'ok')
        path.chmod(0o600)
        real_open = os.open
        hits = [1]

        def flaky_open(p, *args, **kwargs):
            if str(p) == str(path) and hits[0]:
                hits[0] -= 1
                raise PermissionError(13, 'held')
            return real_open(p, *args, **kwargs)

        with mock.patch.object(os, 'open', flaky_open):
            with distribution._read(path) as (stream, _):
                self.assertEqual(stream.read(), b'ok')
        self.assertEqual(hits[0], 0)

        with (mock.patch.object(os, 'open', side_effect=PermissionError(13, 'held')) as open_mock,
              self.assertRaises(PermissionError)):
            with distribution._read(path):
                self.fail('should not enter')
        self.assertEqual(open_mock.call_count, 3)

    @unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
    def test_distribution_publish_retries_replace_and_cleanup_unlink(self):
        core_dir = self.root / 'vpn-core'
        self.root.chmod(0o700)
        core_dir.mkdir(mode=0o700)
        target = core_dir / 'active.json'
        real_replace, real_unlink = os.replace, Path.unlink
        hits = [1]

        def flaky_replace(src, dst):
            if hits[0]:
                hits[0] -= 1
                raise PermissionError(13, 'held')
            return real_replace(src, dst)

        with mock.patch.object(os, 'replace', flaky_replace):
            with distribution._publish(target) as stream:
                stream.write(b'{}')
        self.assertEqual(target.read_bytes(), b'{}')
        self.assertEqual(hits[0], 0)

        unlink_hits = [1]

        def flaky_unlink(self_path, *args, **kwargs):
            if self_path.name.startswith('.stage-') and unlink_hits[0]:
                unlink_hits[0] -= 1
                raise PermissionError(13, 'held')
            return real_unlink(self_path, *args, **kwargs)

        with (mock.patch.object(os, 'replace', side_effect=PermissionError(13, 'held')),
              mock.patch.object(Path, 'unlink', flaky_unlink),
              self.assertRaises(PermissionError)):
            with distribution._publish(target) as stream:
                stream.write(b'{"v":2}')
        self.assertEqual(unlink_hits[0], 0)
        self.assertEqual(list(core_dir.glob('.stage-*')), [])

    @unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
    def test_distribution_publish_rechecks_target_before_retry_replace(self):
        core_dir = self.root / 'vpn-core'
        self.root.chmod(0o700)
        core_dir.mkdir(mode=0o700)
        target = core_dir / 'active.json'
        target.write_bytes(b'{}')
        target.chmod(0o600)
        real_replace = os.replace
        calls = [0]

        def racing_replace(src, dst):
            calls[0] += 1
            if calls[0] == 1:
                target.write_bytes(b'{"changed":true}')
                raise PermissionError(13, 'held')
            return real_replace(src, dst)

        with (mock.patch.object(os, 'replace', racing_replace),
              self.assertRaisesRegex(VpnError, '^changed_file$')):
            with distribution._publish(target) as stream:
                stream.write(b'{"mine":1}')
        self.assertEqual(calls[0], 1)
        self.assertEqual(target.read_bytes(), b'{"changed":true}')
        self.assertEqual(list(core_dir.glob('.stage-*')), [])

    # -- Finding 20: port_saved.write_private --

    def test_port_saved_write_private_retries_replace_and_cleanup_unlink(self):
        target = self.root / 'ssh-profiles.json'
        real_replace, real_unlink = os.replace, Path.unlink
        hits = [1]

        def flaky_replace(src, dst):
            if hits[0]:
                hits[0] -= 1
                raise PermissionError(13, 'held')
            return real_replace(src, dst)

        with mock.patch.object(os, 'replace', flaky_replace):
            port_saved.write_private(target, {'a': 1})
        self.assertEqual(json.loads(target.read_text(encoding='utf-8')), {'a': 1})
        self.assertEqual(hits[0], 0)

        unlink_hits = [1]

        def flaky_unlink(self_path, *args, **kwargs):
            if self_path.parent == self.root and self_path != target and unlink_hits[0]:
                unlink_hits[0] -= 1
                raise PermissionError(13, 'held')
            return real_unlink(self_path, *args, **kwargs)

        with (mock.patch.object(os, 'replace', side_effect=PermissionError(13, 'held')),
              mock.patch.object(Path, 'unlink', flaky_unlink),
              self.assertRaisesRegex(VpnError, '^ssh_storage$')):
            port_saved.write_private(target, {'a': 2})
        self.assertEqual(unlink_hits[0], 0)
        self.assertEqual([p.name for p in self.root.iterdir()], ['ssh-profiles.json'])


    # -- Finding 22: node_port_resume._Checkpoint.save --


    # -- Finding 35: wireguard profile, port_windows, schedule --

    def test_wireguard_read_local_conf_retries_open(self):
        path = self.root / 'wg.conf'
        path.write_bytes(b'[Interface]\n')
        real_open = os.open
        hits = [1]

        def flaky_open(p, *args, **kwargs):
            if str(p) == str(path) and hits[0]:
                hits[0] -= 1
                raise PermissionError(13, 'held')
            return real_open(p, *args, **kwargs)

        with mock.patch.object(os, 'open', flaky_open):
            raw, _ = wg_profile.read_local_conf(path)
        self.assertEqual(raw, b'[Interface]\n')
        self.assertEqual(hits[0], 0)

        with (mock.patch.object(os, 'open', side_effect=PermissionError(13, 'held')) as open_mock,
              self.assertRaisesRegex(wg_profile.WireGuardProfileError, '^conf_unreadable$')):
            wg_profile.read_local_conf(path)
        self.assertEqual(open_mock.call_count, 3)


    # -- Finding 36: node_port._policy --

    def test_node_port_policy_retries_denylist_read(self):
        deny = self.root / 'denylist.txt'
        deny.write_text('blocked.invalid\n', encoding='utf-8')
        real_read_text = Path.read_text
        hits = [1]

        def flaky_read(self_path, *args, **kwargs):
            if self_path == deny and hits[0]:
                hits[0] -= 1
                raise PermissionError(13, 'held')
            return real_read_text(self_path, *args, **kwargs)

        parse = lambda text: SimpleNamespace(error=None, invalid=(), digest='d', match=lambda _: False)
        with mock.patch.object(Path, 'read_text', flaky_read):
            self.assertEqual(node_port._policy(self.root, [], 'ok.invalid', None, parse_rules=parse), 'd')
        self.assertEqual(hits[0], 0)

        with (mock.patch.object(Path, 'read_text', side_effect=PermissionError(13, 'held')) as read_mock,
              self.assertRaisesRegex(VpnError, '^local_policy$')):
            node_port._policy(self.root, [], 'ok.invalid', None, parse_rules=parse)
        self.assertEqual(read_mock.call_count, 3)

    # -- Finding 37: PersonalPool._eligible_items --


    # -- Finding 38: home_resume.home_network --


    # -- Finding 43: profile_store.forget --

    def test_profile_store_forget_retries_unlink_and_clears_memory_on_failure(self):
        store_dir = self.root / 'vpn-policy'
        store_dir.mkdir(mode=0o700)
        index = store_dir / 'profiles.sqlite3'
        index.write_bytes(b'db')
        index.chmod(0o600)
        desk = SimpleNamespace(path=self.root / 'desk.sqlite3', lock=nullcontext())
        pv = SimpleNamespace(lock=nullcontext(), desk=desk, _policy_review='review', _policy_files={'k': 'v'})
        real_unlink = Path.unlink
        hits = [1]

        def flaky_unlink(self_path, *args, **kwargs):
            if self_path == index and hits[0]:
                hits[0] -= 1
                raise PermissionError(13, 'held')
            return real_unlink(self_path, *args, **kwargs)

        with (mock.patch.object(profile_store.vpn_grants, '_check_file'),
              mock.patch.object(Path, 'unlink', flaky_unlink)):
            self.assertEqual(profile_store.forget(pv, dict(action='forget', confirm=True)), dict(forgotten=True))
        self.assertFalse(index.exists())
        self.assertIsNone(pv._policy_review)
        self.assertEqual(pv._policy_files, {})

        index.write_bytes(b'db')
        index.chmod(0o600)
        pv._policy_review = 'review'
        pv._policy_files = {'k': 'v'}
        with (mock.patch.object(profile_store.vpn_grants, '_check_file'),
              mock.patch.object(Path, 'unlink', side_effect=PermissionError(13, 'held')) as u_mock,
              self.assertRaisesRegex(VpnError, '^profile_storage$')):
            profile_store.forget(pv, dict(action='forget', confirm=True))
        self.assertEqual(u_mock.call_count, 3)
        self.assertIsNone(pv._policy_review)
        self.assertEqual(pv._policy_files, {})
