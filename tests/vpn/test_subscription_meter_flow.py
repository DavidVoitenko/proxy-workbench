"""One real loopback subscription and metered listener. The local upstream never forwards."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import usage as device_usage, grants as vpn_grants, server as vpn_subscription
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base.storage import private_windows as storage
from proxy_workbench.vpn.exits import VpnError
from tests.proxies.own import test_listener_device_usage as listener
from tests.vpn.sharing import test_vpn_subscription as subscription
from tests.vpn.sharing import test_privatewin322 as native


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class SubscriptionMeterFlow(unittest.TestCase):
    check = listener.ListenerDeviceUsage.check
    connect = listener.ListenerDeviceUsage.connect
    denied = listener.ListenerDeviceUsage.denied
    transfer = listener.ListenerDeviceUsage.transfer
    request = subscription.SubscriptionTests.request

    def issue(self, ids):
        self.subs = vpn_subscription.Subscriptions(self.desk)
        self.addCleanup(self.subs.close)
        self.selection = dict(id=ids[0], revision=1, storage='session')
        self.answer = self.subs.issue([self.selection], kind='links', ttl=600, confirm=True)
        return self.answer['grant']['id']

    def cli(self, command, *args):
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = device_usage.main(['--data', str(self.home), '--json', command, '--device', self.device,
                                      *args])
        self.assertEqual(code, 0)
        return json.loads(stream.getvalue())

    def setUp(self):
        listener.ListenerDeviceUsage.setUp(self)
        self.cli('set-limit', '--period', 'total', '--limit-bytes', '4096', '--confirm')
        self.store = device_usage.DeviceUsageStore(self.home, read_only=True)

    def options(self):
        return [r['id'] for r in self.desk.handle('device-options', self.selection)['grants']]

    def read(self, counts=None, *, status=200):
        code, headers, body = self.request(self.answer['url'])
        self.assertEqual(code, status)
        if counts is None:
            self.assertNotIn('subscription-userinfo', headers)
        else:
            up, down, limit = counts
            self.assertEqual(headers['subscription-userinfo'], f'upload={up}; download={down}; total={limit}')
            self.assertEqual(int(headers['X-PWB-Gateway-Remaining-Bytes']), 1_000_000 - up - down)
        if code != 200:
            self.assertNotIn('X-PWB-Gateway-Remaining-Bytes', headers)
            self.assertFalse(body)
        for marker in ('private.invalid', 'private-pass', 'alice', 'bob', self.device, self.ids[0], 'pwg_'):
            self.assertNotIn(marker, json.dumps(headers))

    def test_device_ledger_matches_settled_traffic_once_until_exhaustion_and_revocation(self):
        self.assertEqual(self.options(), [self.device])
        self.read()
        self.connect()
        first = self.transfer()
        self.read()
        self.assertEqual(self.options(), [])
        self.desk.handle('disconnect', {})
        self.read((*first, 4096))
        self.read((*first, 4096))
        self.assertEqual(self.connect()['listener']['device_budget']['remaining_bytes'], 4096 - sum(first))
        second = self.transfer(403)
        self.read()
        self.desk.handle('disconnect', {})
        self.desk.handle('disconnect', {})
        up, down = (a + b for a, b in zip(first, second))
        rows = self.store.sessions(device_id=self.device)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r['verified'] and r['state'] == 'settled' for r in rows))
        self.assertEqual(sum(r['failed_bytes'] for r in rows), sum(second))
        total = up + down
        report, = self.cli('summary')['devices']
        self.assertEqual(report['budget']['accounted_bytes'], total)
        self.assertEqual(report['budget']['remaining_bytes'], 4096 - total)
        self.read((up, down, 4096))
        self.cli('renew', '--limit-bytes', str(total), '--confirm')
        self.assertEqual(self.store.check_access(self.device)['remaining_bytes'], 0)
        self.denied('budget_exhausted')
        self.read((up, down, total))
        self.assertEqual(self.options(), [])
        self.cli('renew', '--limit-bytes', str(total + 64), '--confirm')
        self.assertEqual(self.options(), [self.device])
        self.read((up, down, total + 64))
        self.assertEqual(self.store.sessions(device_id=self.device), rows)
        self.subs.revoke(self.device)
        self.read(status=404)
        self.denied('device_denied')
        self.assertEqual(self.options(), [])

    def test_disconnect_retry_after_lost_commit_ack_is_idempotent(self):
        self.connect()
        counts = self.transfer()
        store = self.desk._listener_usage.store
        end = store.end_session

        def lost(*args, **kwargs):
            end(*args, **kwargs)
            raise OSError('simulated lost acknowledgement')

        with patch.object(store, 'end_session', side_effect=lost):
            with self.assertRaisesRegex(personal.PersonalError, '^device_usage_unavailable$'):
                self.desk.handle('disconnect', {})
        self.desk.handle('disconnect', {})
        self.read((*counts, 4096))
        self.assertEqual(len(self.store.sessions(device_id=self.device)), 1)
        self.assertEqual(self.connect()['listener']['device_budget']['remaining_bytes'], 4096 - sum(counts))
        self.desk.handle('disconnect', {})

    def test_retry_cannot_accept_a_different_settlement(self):
        self.connect()
        self.transfer()
        store = self.desk._listener_usage.store
        end = store.end_session

        def mismatch(*args, **kwargs):
            kwargs['bytes_down'] += 1
            end(*args, **kwargs)
            raise OSError('simulated lost acknowledgement')

        with patch.object(store, 'end_session', side_effect=mismatch):
            with self.assertRaisesRegex(personal.PersonalError, '^device_usage_unavailable$'):
                self.desk.handle('disconnect', {})
        with self.assertRaisesRegex(personal.PersonalError, '^device_usage_unavailable$'):
            self.desk.handle('disconnect', {})
        self.denied('device_usage_unavailable')
        self.assertEqual(len(self.store.sessions(device_id=self.device)), 1)

    def test_last_byte_hits_live_ceiling_and_get_keeps_final_counts(self):
        self.cli('renew', '--limit-bytes', '1', '--confirm')
        self.assertEqual(self.connect()['listener']['device_budget']['remaining_bytes'], 1)
        listener.ListenerDeviceUsage.client(self)
        with self.upstream.accept()[0] as upstream:
            upstream.settimeout(3)
            self.assertEqual(upstream.recv(4096), b'G')
            self.assertEqual(upstream.recv(4096), b'')
        refused = listener.ListenerDeviceUsage.client(self)
        self.assertIn(b' 429 ', refused.recv(4096))
        self.read()
        self.desk.handle('disconnect', {})
        self.read((1, 0, 1))
        self.assertEqual(self.store.check_access(self.device)['remaining_bytes'], 0)
        self.denied('budget_exhausted')
        self.assertEqual(self.options(), [])
        self.grants.revoke(self.device)
        self.read(status=404)


class JournalOfAnotherCommit(unittest.TestCase):
    """A device refresh is recorded after its reply, while the owner may already open a port."""
    sid, path = native.WindowsApiTests.sid, native.WindowsApiTests.path
    volume = native.WindowsApiTests.volume
    convert = native.WindowsApiTests.convert
    hold = native.WindowsApiTests.hold

    def setUp(self):
        native.WindowsApiTests.setUp(self)
        self.deleted = set()

    def info(self, handle, pointer):
        native.WindowsApiTests.info(self, handle, pointer)
        if handle.value in self.deleted:
            pointer._obj.links = 0
        return True

    def closed(self):
        return [call.args[0].value for call in self.kernel.CloseHandle.call_args_list]

    def test_deleted_journal_is_absent(self):
        self.deleted = {4}
        self.kernel.CreateFileW.side_effect = [1, 2, 3, 4] + [self.invalid] * 3
        with self.hold():
            self.assertEqual(self.closed(), [4])
        self.assertEqual([call.args[0] for call in self.kernel.CreateFileW.call_args_list[3:]],
                         [str(self.path) + suffix for suffix in ('-journal', '-journal', '-wal', '-shm')])

    def test_security_query_that_fails_because_of_the_deletion(self):
        def descriptor(security, kernel, handle):
            if handle.value == 4:
                self.deleted = {4}
                raise OSError('file deleted')
            return self.directory if handle.value in (1, 2) else self.file

        self.acl.side_effect = descriptor
        self.kernel.CreateFileW.side_effect = [1, 2, 3, 4] + [self.invalid] * 3
        with self.hold():
            pass
        self.kernel.CreateFileW.side_effect = [1, 2, 3, 5] + [self.invalid] * 2
        self.acl.side_effect = [self.directory, self.file, OSError('still there')]
        with self.assertRaisesRegex(VpnError, '^private_storage_unavailable$'), self.hold():
            self.fail()

    def test_file_that_stops_answering_is_looked_up_again(self):
        def info(handle, pointer):
            return handle.value < 4 and JournalOfAnotherCommit.info(self, handle, pointer)

        self.kernel.GetFileInformationByHandle.side_effect = info
        self.kernel.CreateFileW.side_effect = [1, 2, 3, 4] + [self.invalid] * 3
        with self.hold():
            self.assertEqual(self.closed(), [4])
        # A file that is still there is never accepted without an answer.
        self.kernel.CloseHandle.reset_mock()
        self.kernel.CreateFileW.side_effect = range(1, 100)
        with self.assertRaisesRegex(VpnError, '^store_unavailable$'), self.hold():
            self.fail()
        self.assertEqual(sorted(self.closed()), list(range(1, 4 + storage._JOURNAL_CHECKS)))

    def test_next_journal_must_pass_every_check(self):
        self.deleted = {4}
        self.acl.side_effect = [self.directory, self.file, self.file + '(A;;FR;;;WD)']
        self.kernel.CreateFileW.side_effect = [1, 2, 3, 4, 5]
        with self.assertRaisesRegex(VpnError, '^unsafe_permissions$'), self.hold():
            self.fail()
        self.assertEqual(self.closed(), [4, 5, 3, 2, 1])

    def test_endless_replacement_stops(self):
        self.deleted = set(range(4, 100))
        self.kernel.CreateFileW.side_effect = range(1, 100)
        with self.assertRaisesRegex(VpnError, '^store_unavailable$'), self.hold():
            self.fail()
        self.assertEqual(sorted(self.closed()), list(range(1, 4 + storage._JOURNAL_CHECKS)))

    def test_main_file_without_a_name_is_refused(self):
        self.deleted = {3}
        self.kernel.CreateFileW.side_effect = [1, 2, 3]
        with self.assertRaisesRegex(VpnError, '^unsafe_path$'), self.hold():
            self.fail()


@unittest.skipUnless(os.name == 'nt', 'NTFS deletion of an open file')
class NativeJournal(unittest.TestCase):
    def test_commit_between_opening_and_inspecting_the_journal(self):
        grants = vpn_grants.GrantStore(self.enterContext(tempfile.TemporaryDirectory()))
        journal = Path(str(grants._path) + '-journal')
        original, removed = storage._Windows._open, []

        def opened(api, path, **options):
            if str(path) == str(journal) and not removed:
                journal.touch()
                handle = original(api, path, **options)
                journal.unlink()
                removed.append(handle)
                return handle
            return original(api, path, **options)

        with patch.object(storage._Windows, '_open', opened):
            self.assertEqual(grants.status()['grants'], [])
        self.assertEqual(len(removed), 1)
        self.assertFalse(journal.exists())
