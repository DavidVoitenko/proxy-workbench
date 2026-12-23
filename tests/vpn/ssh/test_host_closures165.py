"""Public CLI checks with synthetic SSH receipts and a disposable local marker directory."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import shlex
import shutil
import sys
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.ssh import host as ssh_host, host_worker as ssh_host_worker
from tests.vpn.ssh import test_host_closure159 as single


@unittest.skipUnless(os.name == 'posix', 'POSIX signals')
class WorkerCleanup(unittest.IsolatedAsyncioTestCase):
    async def worker(self, program):
        return await asyncio.create_subprocess_exec(sys.executable, '-I', '-S', '-c', program,
                                                    stdout=asyncio.subprocess.PIPE)

    async def test_finished_worker_reports_its_own_status(self):
        # Hold the asyncio thread that collects the status until cleanup runs.
        collect, wait = threading.Event(), os.waitpid

        def late(pid, flags):
            if flags == 0 and threading.current_thread() is not threading.main_thread():
                collect.wait(10)
            return wait(pid, flags)

        self.enterContext(patch.object(os, 'waitpid', late))
        proc = await self.worker('raise SystemExit(3)')
        self.assertEqual(await proc.stdout.read(), b'')
        asyncio.get_running_loop().call_later(.05, collect.set)
        await ssh_host._kill(proc)
        # asyncio reports 255 exactly when it logs "Unknown child process".
        self.assertEqual(await proc.wait(), 3)

    async def test_interrupted_cleanup_still_stops_a_running_worker(self):
        proc = await self.worker('import time; time.sleep(60)')
        cleanup = asyncio.create_task(ssh_host._kill(proc))
        await asyncio.sleep(0)
        cleanup.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await cleanup
        self.assertEqual(await asyncio.wait_for(proc.wait(), 10), -9)


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.getuid() != 0, 'ordinary POSIX login')
class HostClosures(unittest.TestCase):
    save = single.HostClosure.save
    cli = single.HostClosure.cli
    approve = single.HostClosure.approve
    process = single.HostClosure.process
    disconnect = single.HostClosure.disconnect
    response = single.HostClosure.response

    def setUp(self):
        self.local_exec = asyncio.create_subprocess_exec
        single.HostClosure.setUp(self)
        self.launch = self.args
        self.receipts = []
        self.source = self.base / 'closures.txt'
        self.issue(3)
        self.source.chmod(0o600)

    def issue(self, count):
        for _ in range(count):
            self.args = self.launch
            self.disconnect(lines=(b'',))
            self.receipts.append(self.receipt)
        self.sessions = [value.split('.')[1] for value in self.receipts]
        self.args = [*self.args[:-2], '--check-closures', str(self.source)]
        self.source.write_bytes(('\n'.join(self.receipts) + '\n').encode())

    def call(self, *options, status=0, code=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(__main__.main([*self.args, *options]), status, err.getvalue())
        self.assertEqual(json.loads(err.getvalue()) if err.getvalue() else None, {'code': code} if code else None)
        for secret in ('hc1.', str(self.identity), str(self.source), 'PRIVATE KEY', 'private diagnostic',
                       *(receipt.split('.')[2] for receipt in self.receipts)):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        return json.loads(out.getvalue()) if out.getvalue() else None

    def review(self, *options, pending=(1, 2, 3)):
        before = self.spawn.call_count
        preview = self.call(*options)
        self.assertEqual(self.spawn.call_count, before)
        self.assertEqual((preview['action'], preview['profile']), ('check_closures', 'files'))
        self.assertTrue(preview['read_only'])
        self.assertFalse(preview['system_routes'])
        self.assertEqual(preview['check_rows'], list(pending))
        self.assertEqual(preview['rows'], [dict(row=i, session=s, state='unconfirmed' if i in pending else 'closed')
                                           for i, s in enumerate(self.sessions, 1)])
        return [*options, '--confirm-owner', '--confirm-check', '--confirm', preview['confirm']]

    def test_real_inspector_without_ssh_then_only_one_missing_acknowledgement(self):
        markers = self.base / '.proxy-workbench-host'
        markers.mkdir(mode=0o700)
        files = [markers / ('.closed-' + s) for s in self.sessions]
        for path in files[::2]:
            path.touch(mode=0o600)
        before = self.bookmarks.path.read_bytes(), self.source.read_bytes()

        async def local(*command, **kwargs):
            self.assertEqual(shlex.split(command[-1]), ['exec', '/usr/bin/python3', '-I', '-B', '-u', '-c',
                                                       ssh_host_worker.CHECK_CLOSURE])
            self.assertEqual(command[-2], self.spec['server'])
            self.assertIn('StrictHostKeyChecking=yes', command)
            self.assertIn('ConnectionAttempts=1', command)
            self.assertNotIn('-L', command)
            self.assertFalse(any(s in str(command) for s in self.sessions))
            script = "import sys; sys.platform = 'linux'\n" + ssh_host_worker.CHECK_CLOSURE
            kwargs['env'] = {'HOME': str(self.base)}
            proc = await self.local_exec(sys.executable, '-I', '-B', '-u', '-c', script, **kwargs)
            read = proc.stdout.readline

            async def readline():
                line = await read()
                if not line:
                    # A refused receipt ends the worker. Collect its status
                    # before the caller cleans up: on Python 3.11 and 3.12 a
                    # kill() at this moment takes the status away from the
                    # asyncio thread, which then logs a warning to stderr.
                    await proc.wait()
                return line

            proc.stdout.readline = readline
            return proc

        self.spawn.side_effect = local
        self.file.unlink()
        approval = self.review()
        result = self.call(*approval, status=2)
        self.assertEqual(self.spawn.call_count, 3)
        self.assertEqual(result['state'], 'cleanup_unconfirmed')
        self.assertFalse(result['cleanup_confirmed'])
        self.assertEqual([r['state'] for r in result['rows']], ['closed', 'unconfirmed', 'closed'])
        self.assertEqual(set(markers.iterdir()), set(files[::2]))
        retry = ['--retry-unconfirmed', result['retry']]
        self.call(*retry, *approval, status=2, code='review_changed')
        fresh = self.review(*retry, pending=[2])
        self.call(*fresh[2:], status=2, code='review_changed')
        files[1].touch(mode=0o600)
        result = self.call(*fresh)
        self.assertEqual(self.spawn.call_count, 4)
        self.assertEqual(result['state'], 'closed')
        self.assertTrue(result['cleanup_confirmed'])
        self.assertNotIn('retry', result)
        self.assertEqual(before, (self.bookmarks.path.read_bytes(), self.source.read_bytes()))
        self.assertEqual(set(markers.iterdir()), set(files))

    def test_all_receipts_must_match_before_review(self):
        data = self.source.read_bytes()
        last = self.receipts[-1]
        bad = last[:-1] + ('a' if last[-1] != 'a' else 'b')
        for raw in (data + b'\n', data + b'private diagnostic', data + b'\xff', data + b'\0',
                    data + last.encode(), b' ' + data, data.upper(), data.replace(last.encode(), bad.encode())):
            self.source.write_bytes(raw)
            self.assertIsNone(self.call(status=2, code='invalid_receipt'))
        self.source.write_bytes(data)
        self.save(user='another')
        self.call(status=2, code='invalid_receipt')
        self.spawn.assert_not_called()

    def test_private_bounded_input(self):
        self.issue(5)
        self.source.write_bytes('\r\n'.join(self.receipts).encode())
        self.review(pending=range(1, 9))
        self.issue(1)
        self.call(status=2, code='invalid_receipt')
        self.source.write_text(self.receipts[0])
        self.source.chmod(0o644)
        self.call(status=2, code='private_receipt_file_required')
        self.source.chmod(0o600)
        link = self.base / 'link'
        link.hardlink_to(self.source)
        self.call(status=2, code='private_receipt_file_required')
        link.unlink()
        link.symlink_to(self.source)
        self.args[-1] = str(link)
        self.call(status=2, code='unsafe_path')
        self.spawn.assert_not_called()

    def test_approval_scope_and_saved_profile_only(self):
        approval = self.review()
        for flags in (['--check-closure', self.receipt], ['--check-closures', str(self.source)], ['--check-nodes'],
                      ['--confirm-credentials'], ['--confirm-deploy'], ['--sing-box'], ['--output', str(self.base)]):
            self.call(*flags, status=2, code='invalid_arguments')
        for flag in approval[:2]:
            self.call(*(v for v in approval if v != flag), status=2, code='confirmation_required')
        self.call(*approval[:-1], self.launch_review[1], status=2, code='review_changed')
        with patch.object(ssh_host.time, 'time', return_value=int(approval[-1].split('.')[1]) + 300):
            self.call(*approval, status=2, code='review_expired')
        shutil.copy2(self.source, self.base / 'copy')
        (self.base / 'copy').replace(self.source)
        self.call(*approval, status=2, code='review_changed')
        self.args[2:4] = self.manual
        self.call(status=2, code='invalid_arguments')
        self.spawn.assert_not_called()

    def test_one_row_still_needs_its_own_batch_review(self):
        self.source.write_text(self.receipt)
        self.sessions = [self.session]
        approved = self.review(pending=[1])
        self.args[-2:] = ['--check-closure', self.receipt]
        self.call(*approved, status=2, code='review_changed')
        self.call('--retry-unconfirmed', 'invalid', status=2, code='invalid_arguments')
        single_review = self.call()['confirm']
        self.args[-2:] = ['--check-closures', str(self.source)]
        self.call(*approved[:-1], single_review, status=2, code='review_changed')
        self.spawn.assert_not_called()

    def test_policy_change_stops_before_writing_another_id(self):
        approval = self.review()
        proc = self.response()

        async def deny(*args, **kwargs):
            (self.base / 'denylist.txt').write_text(self.spec['server'])
            return proc

        self.spawn.side_effect = deny
        report = self.call(*approval, status=2, code='local_policy')
        self.assertEqual([r['state'] for r in report['rows']], ['unconfirmed'] * 3)
        proc.stdin.write.assert_not_called()
        self.spawn.assert_called_once()
        self.call(status=2, code='local_policy')

    def test_wrong_reply_or_ssh_failure_does_not_skip_rows(self):
        first, second, third = self.sessions
        procs = [self.response(line=f'closed {second}\n'.encode()),
                 self.response(line=f'closed {second}\n'.encode(), status=255),
                 self.response(extra=b'private diagnostic')]
        self.spawn.side_effect = procs
        result = self.call(*self.review(), status=2)
        for proc, session in zip(procs, (first, second, third)):
            proc.stdin.write.assert_called_once_with(session.encode('ascii'))
        self.assertEqual([r['state'] for r in result['rows']], ['unconfirmed'] * 3)
        retry = result['retry']
        self.call('--retry-unconfirmed', retry.replace('.uuu.', '.cuu.'), status=2, code='invalid_retry')
        self.source.write_text('\n'.join(reversed(self.receipts)))
        self.call('--retry-unconfirmed', retry, status=2, code='invalid_retry')
        self.assertEqual(self.spawn.call_count, 3)

    def test_revoke_or_edit_during_check_blocks_later_sessions(self):
        for path in (self.source, self.bookmarks.path):
            approval = self.review()
            first = self.response(line=f'closed {self.sessions[0]}\n'.encode())
            second = self.response()

            async def change(*args, **kwargs):
                if self.spawn.call_count == 1:
                    return first
                replacement = self.base / 'replacement'
                shutil.copy2(path, replacement)
                replacement.replace(path)
                return second

            self.spawn.side_effect = change
            result = self.call(*approval, status=2, code='review_changed')
            self.assertEqual([r['state'] for r in result['rows']], ['closed', 'unconfirmed', 'unconfirmed'])
            self.assertEqual(self.spawn.call_count, 2)
            second.stdin.write.assert_not_called()
            self.spawn.reset_mock()

    def test_interrupt_and_two_retries_accumulate_only_verified_rows(self):
        first, second, third = self.sessions
        self.spawn.side_effect = [self.response(line=f'closed {first}\n'.encode()), KeyboardInterrupt()]
        interrupted = self.call(*self.review(), status=130)
        self.assertEqual(interrupted['state'], 'interrupted')
        self.spawn.side_effect = [self.response(line=b''), self.response(line=f'closed {third}\n'.encode())]
        partial = self.call(*self.review('--retry-unconfirmed', interrupted['retry'], pending=[2, 3]), status=2)
        last = self.response(line=f'closed {second}\n'.encode())
        done = self.call(*self.review('--retry-unconfirmed', partial['retry'], pending=[2]))
        self.assertTrue(done['cleanup_confirmed'])
        last.stdin.write.assert_called_once_with(second.encode())
        self.assertEqual(self.spawn.call_count, 5)
