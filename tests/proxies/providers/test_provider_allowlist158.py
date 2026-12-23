"""Restart the public provider-allowlist command over a GET-only synthetic wire."""
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import httpx

from proxy_workbench import __main__ as cli
from proxy_workbench.proxies.providers import allowlist as allow
from tests.proxies.providers import test_provider_watch140 as fixture
from tests.proxies.providers.test_provider_allowlist139 import KEY, NEW, NOW, OLD, OTHER, Terminal


class ResumeTests(unittest.TestCase):
    respond = fixture.WatchTests.respond
    wait = fixture.WatchTests.wait

    def setUp(self):
        fixture.WatchTests.setUp(self)
        self.state = self.path.with_name('state.json')

    def invoke(self, *extra, draft=True, snapshot=None, watch=True):
        args = ['provider-allowlist', '--snapshot', str(snapshot or self.path)]
        if watch:
            args.extend(['--watch-ip', '--checks', '1', '--watch-state', str(self.state)])
            if draft:
                args.extend(['--draft', str(self.draft)])
        out, err = io.StringIO(), Terminal()
        with patch.object(allow.sys, 'stdin', Terminal()), redirect_stdout(out), redirect_stderr(err):
            code = cli.main([*args, *extra])
        for marker in (KEY, NEW, OLD, OTHER, str(self.path.parent), 'vendor-secret'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        self.assertFalse(self.writes)
        return code, [json.loads(line) for line in out.getvalue().splitlines()]

    def test_restart_suppresses_duplicate_and_tracks_return_and_updated_usage(self):
        self.assertEqual(self.invoke(), (0, [{'event': 'started', 'state': 'changed', 'draft': True}]))
        revisions = [path.stat().st_ino for path in (self.state, self.draft)]
        self.assertEqual(self.invoke(), (0, []))
        self.assertEqual(revisions, [path.stat().st_ino for path in (self.state, self.draft)])
        self.assertEqual((self.prompt.call_count, len(self.requests)), (2, 6))
        if os.name == 'posix':
            self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        for marker in (KEY, NEW, OLD, OTHER, str(self.path.parent), NOW):
            self.assertNotIn(marker, self.state.read_text())
        self.rows[1]['last_used_at'] = NOW
        self.assertEqual(self.invoke(), (0, []))
        candidate = json.loads(self.draft.read_text())
        self.assertEqual(candidate['owned_authorization'], self.rows[1])
        self.assertFalse(candidate['exclusive_ip'])
        self.assertIsNone(candidate['approved_at'])
        self.assertIsNone(candidate['additional_cost_usd'])
        self.current = OLD
        self.assertEqual(self.invoke(), (0, [{'event': 'returned', 'state': 'current', 'draft': False}]))
        self.assertIsNone(json.loads(self.draft.read_text())['new_ip'])
        self.current = OTHER
        self.assertEqual(self.invoke(), (0, [{'event': 'changed', 'state': 'already_authorized', 'draft': False}]))
        self.current = NEW
        self.assertEqual(self.invoke(), (0, [{'event': 'changed', 'state': 'changed', 'draft': True}]))
        self.assertEqual(json.loads(self.draft.read_text())['new_ip'], NEW)

    def test_429_wait_survives_exit_and_refreshes_only_after_deadline(self):
        self.invoke()
        self.before = lambda request: httpx.Response(429, headers={'Retry-After': '900'})
        self.assertEqual(self.invoke(), (2, [{'event': 'rate_limited', 'state': 'rate_limited',
                                              'draft': False, 'wait_seconds': 900}]))
        self.assertIsNone(json.loads(self.draft.read_text())['new_ip'])
        self.now += 123
        self.before = lambda request: self.assertEqual(self.sleeps, [777])
        self.assertEqual(self.invoke(), (0, [{'event': 'resumed', 'state': 'changed', 'draft': True}]))
        self.assertEqual(json.loads(self.state.read_text())['retry_at'], 0)

    def test_no_draft_recovers_after_outage_and_compares_last_ip(self):
        self.invoke(draft=False)

        def fail(request):
            raise httpx.ReadError('vendor-secret')

        self.before = fail
        self.assertEqual(self.invoke(draft=False)[1][0]['state'], 'unavailable')
        self.assertEqual(self.invoke(draft=False), (2, []))
        self.before = lambda request: None
        self.current = OLD
        self.assertEqual(self.invoke(draft=False), (0, [{'event': 'returned', 'state': 'current', 'draft': False}]))
        self.assertFalse(self.draft.exists())

    def test_wrong_input_edited_draft_or_approval_never_reused(self):
        self.invoke()
        self.prompt.reset_mock()
        checkpoint = self.state.read_bytes()
        original = self.draft.read_bytes()
        self.assertEqual(self.invoke(draft=False)[1][0]['error'], 'watch_mismatch')
        for change in ({'plan_id': 72}, {'monthly_price_usd': 10},
                       {'owned_authorization': dict(self.rows[1], id=88)}):
            self.path.write_text(json.dumps(dict(self.snapshot, **change)))
            self.assertEqual(self.invoke()[1][0]['error'], 'watch_mismatch')
        self.path.write_text(json.dumps(self.snapshot))
        for path in (self.state, self.draft):
            self.assertEqual(self.invoke('--apply', watch=False, snapshot=path)[0], 2)
        self.assertEqual(self.draft.read_bytes(), original)
        self.draft.write_text(json.dumps(dict(json.loads(original), approved_at=NOW)))
        self.assertEqual(self.invoke()[1][0]['error'], 'draft_changed')
        self.assertIn(NOW, self.draft.read_text())
        self.assertEqual(self.state.read_bytes(), checkpoint)
        self.prompt.assert_not_called()

    def test_standalone_or_missing_draft_is_not_silently_adopted(self):
        self.invoke()
        self.prompt.reset_mock()
        checkpoint = self.state.with_suffix('.safe')
        self.state.rename(checkpoint)
        self.assertEqual(self.invoke()[1][0]['error'], 'draft_exists')
        checkpoint.rename(self.state)
        self.draft.rename(self.draft.with_suffix('.safe'))
        self.assertEqual(self.invoke()[1][0]['error'], 'draft_changed')
        self.assertFalse(self.draft.exists())
        self.prompt.assert_not_called()

    def test_plan_revision_and_replaced_owner_invalidate_on_restart(self):
        self.invoke()
        with patch.dict(self.plan, updated_at=NOW):
            self.assertEqual(self.invoke()[1][0]['error'], 'plan_changed')
        self.assertIsNone(json.loads(self.draft.read_text())['new_ip'])
        self.assertEqual(self.invoke()[1][0]['event'], 'resumed')
        self.rows[1]['created_at'] = NOW
        self.assertEqual(self.invoke()[1][0]['error'], 'authorization_changed')
        self.assertIsNone(json.loads(self.draft.read_text())['new_ip'])

    def test_rejects_conflicts_corruption_and_second_monitor_before_key(self):
        for extra in (['--watch-state', str(self.state)], ['--draft', str(self.draft)], ['--apply']):
            self.assertEqual(self.invoke(*extra)[0], 2)
        self.assertEqual(self.invoke('--watch-state', str(self.state), watch=False)[0], 2)
        with allow._watch_lock(self.path):
            self.assertEqual(self.invoke()[1][0]['error'], 'watch_busy')
        self.state.write_text('{"schema":"webshare-watch-state/1","schema":"vendor-secret"}')
        self.state.chmod(0o600)
        self.assertEqual(self.invoke()[1][0]['error'], 'invalid_watch_state')
        self.assertIn('vendor-secret', self.state.read_text())
        self.prompt.assert_not_called()
        self.assertFalse(self.requests)

    def test_interrupted_pair_recovers_only_matching_files_after_live_poll(self):
        self.invoke()
        publish = allow._WatchFile.publish
        # _WatchFile canonicalizes the parent, including /var on macOS.
        draft = self.draft.resolve()
        for address, after in ((OLD, False), (NEW, True)):
            self.current = address

            def stop(file, raw, after=after):
                if file.path == draft and not after:
                    raise KeyboardInterrupt
                publish(file, raw)
                if file.path == draft and after:
                    raise KeyboardInterrupt

            with patch.object(allow._WatchFile, 'publish', stop):
                self.assertEqual(self.invoke()[0], 130)
            self.assertIsNotNone(json.loads(self.state.read_text())['pending'])
            count = len(self.requests)
            self.assertEqual(self.invoke()[1][0]['event'], 'returned' if address == OLD else 'changed')
            self.assertEqual(self.invoke(), (0, []))
            self.assertEqual(len(self.requests), count + 6)
            self.assertIsNone(json.loads(self.state.read_text())['pending'])
            self.assertEqual(json.loads(self.draft.read_text())['new_ip'], NEW if address == NEW else None)

    @unittest.skipUnless(os.name == 'posix', 'POSIX file modes')
    def test_private_regular_files_only(self):
        self.invoke()
        self.prompt.reset_mock()
        for path in (self.state, self.draft):
            path.chmod(0o644)
            self.assertEqual(self.invoke()[0], 2)
            path.chmod(0o600)
            other = path.with_suffix('.copy')
            path.rename(other)
            path.symlink_to(other)
            self.assertEqual(self.invoke()[0], 2)
            path.unlink()
            path.hardlink_to(other)
            self.assertEqual(self.invoke()[0], 2)
            other.unlink()
        self.prompt.assert_not_called()
