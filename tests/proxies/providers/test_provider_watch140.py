"""Webshare watch using synthetic addresses and a GET-only MockTransport."""
from contextlib import redirect_stderr, redirect_stdout
from email.utils import formatdate
import io
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import allowlist as allow
from tests.proxies.providers import test_provider_allowlist139 as fixture
from tests.proxies.providers.test_provider_allowlist139 import AUTH, KEY, NEW, OLD, OTHER, PLAN, Terminal


class WatchTests(unittest.TestCase):
    def setUp(self):
        fixture.AllowlistTests.setUp(self)
        self.snapshot = {k: self.snapshot[k] for k in ('plan_id', 'monthly_price_usd', 'owned_authorization')}
        self.snapshot['schema'] = 'webshare-watch/1'
        self.path.write_text(json.dumps(self.snapshot))
        self.path.chmod(0o600)
        self.draft = self.path.with_name('draft.json')
        self.now = allow.time.time()
        self.sleeps, self.drafts = [], []
        self.after = lambda: None
        self.enterContext(patch.object(allow, 'time', SimpleNamespace(
            time=lambda: self.now, monotonic=lambda: self.now, sleep=self.wait)))

    def respond(self, request):
        self.assertEqual(request.method, 'GET')
        return fixture.AllowlistTests.respond(self, request)

    def wait(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds
        if self.draft.exists():
            self.assertNotIn(KEY, self.draft.read_text())
            self.drafts.append(json.loads(self.draft.read_text()))
        self.after()

    def watch(self, checks, *args, draft=True):
        cmd = ['--snapshot', str(self.path), '--watch-ip', '--checks', str(checks), *args]
        if draft:
            cmd.extend(['--draft', str(self.draft)])
        out, err = io.StringIO(), Terminal()
        with patch.object(allow.sys, 'stdin', Terminal()), redirect_stdout(out), redirect_stderr(err):
            code = allow.main(cmd)
        for marker in (KEY, OLD, NEW, OTHER, 'vendor-secret', str(self.path)):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        self.assertFalse(self.writes)
        return code, [json.loads(line) for line in out.getvalue().splitlines()]

    def test_only_transitions_are_logged_and_never_approved(self):
        self.rows = [self.rows[1]]
        addresses = iter([OLD, OLD, NEW, NEW, OTHER, OLD])

        def observe(request):
            if request.url.path == AUTH + 'whatsmyip/':
                self.current = next(addresses)

        self.before = observe
        code, events = self.watch(6, '--interval', '120')
        self.assertEqual(code, 0)
        self.assertEqual([e['event'] for e in events], ['started', 'changed', 'changed', 'returned'])
        self.assertEqual([e['draft'] for e in events], [False, True, True, False])
        self.assertEqual(self.sleeps, [120] * 5)
        self.assertEqual(len(self.requests), 18)
        self.prompt.assert_called_once()
        self.assertEqual([d['new_ip'] for d in self.drafts], [NEW, NEW, OTHER])
        for doc in self.drafts:
            self.assertFalse(doc['exclusive_ip'])
            self.assertIsNone(doc['approved_at'])
            self.assertIsNone(doc['additional_cost_usd'])
            self.assertEqual(doc['owned_authorization'], self.rows[0])
        self.assertIsNone(json.loads(self.draft.read_text())['new_ip'])
        if os.name == 'posix':
            self.assertEqual(self.draft.stat().st_mode & 0o777, 0o600)

    def test_draft_is_ineligible_for_apply_and_existing_paths_are_preserved(self):
        self.assertEqual(self.watch(1)[0], 0)
        content = self.draft.read_bytes()
        with self.assertRaisesRegex(allow._Refused, 'invalid_snapshot'):
            allow._snapshot(str(self.draft))
        self.assertEqual(self.watch(1), (2, [dict(state='no_write', error='draft_exists')]))
        self.assertTrue(self.draft.read_bytes() == content)
        self.assertEqual(len(self.requests), 3)

    def test_repeated_429_obeys_longest_delay_even_with_a_failed_close(self):
        class Broken(httpx.SyncByteStream):
            def close(self):
                raise httpx.ReadError(KEY)

        def refuse(request):
            if len(self.requests) == 1:
                date = formatdate(self.now + 900, usegmt=True)
                return httpx.Response(429, headers=[('Retry-After', '120'),
                    ('Retry-After', f'invalid, {date}, 240')], stream=Broken())
            if len(self.requests) == 2:
                return httpx.Response(429, headers={'Retry-After': KEY})

        self.before = refuse
        code, events = self.watch(3, '--interval', '60', draft=False)
        self.assertEqual(code, 0)
        self.assertEqual(self.sleeps, [900, 60])
        self.assertEqual([r['state'] for r in events], ['rate_limited', 'changed'])
        self.assertEqual(events[0]['wait_seconds'], 900)
        self.assertEqual([p for _, p in self.requests].count(PLAN), 3)
        self.assertFalse(self.draft.exists())

    def test_interruption_invalidates_candidate_and_recovery_publishes_fresh_data(self):
        def outage(request):
            if 4 <= len(self.requests) <= 5:
                raise httpx.ReadError('vendor-secret')
        self.before = outage
        code, events = self.watch(4)
        self.assertEqual(code, 0)
        self.assertEqual(self.sleeps, [300] * 3)
        self.assertEqual([r['event'] for r in events], ['started', 'unavailable', 'resumed'])
        self.assertIsNone(self.drafts[1]['new_ip'])
        self.assertEqual(json.loads(self.draft.read_text())['new_ip'], NEW)

    def test_edited_draft_never_overwritten(self):
        def edit():
            self.draft.write_text('user edit')
            self.current = OLD
        self.after = edit
        code, events = self.watch(2)
        self.assertEqual((code, events[-1]['error']), (2, 'draft_changed'))
        self.assertEqual(self.draft.read_text(), 'user edit')

    def test_price_or_record_drift_aborts_and_invalidates(self):
        self.after = lambda: self.plan.update(monthly_price=11.99)
        code, events = self.watch(3)
        self.assertEqual((code, events[-1]['error']), (2, 'cost_unconfirmed'))
        self.assertEqual(len(self.requests), 4)
        self.assertIsNone(json.loads(self.draft.read_text())['new_ip'])

    def test_replaced_authorization_and_existing_destination_never_propose_a_move(self):
        self.current = OTHER
        self.assertEqual(self.watch(1), (0, [dict(event='started', state='already_authorized', draft=False)]))
        self.rows[1]['created_at'] = fixture.NOW
        self.assertEqual(self.watch(1), (2, [dict(error='authorization_changed', state='no_write')]))
        self.assertFalse(self.draft.exists())

    def test_conflicting_switches_do_not_prompt_or_send_anything(self):
        for extra in (('--apply',), ('--interval', '59'), ('--interval', '86401')):
            self.assertEqual(self.watch(1, *extra)[0], 2)
        self.assertEqual(self.watch(0)[0], 2)
        self.prompt.assert_not_called()
        self.assertFalse(self.requests)
