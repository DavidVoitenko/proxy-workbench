"""Private Webshare move over a synthetic transport. No credentials or live endpoints."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import allowlist as allow
from tests.support.offline_guard import offline_network


KEY = 'temporary-key-marker'
OLD = '192.0.2.1'
NEW = '192.0.2.2'
OTHER = '192.0.2.3'
AUTH = '/api/v2/proxy/ipauthorization/'
PLAN = '/api/v2/subscription/plan/71/'
CREATED = '2026-03-01T10:00:00Z'
NOW = '2026-12-16T10:00:00Z'
PHRASE = f'MOVE 71 42 {NEW}\n'


def row(number, ip):
    return dict(id=number, ip_address=ip, created_at=CREATED, last_used_at=None)


class Terminal(io.StringIO):
    def isatty(self):
        return True


class AllowlistTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'owner.json'
        self.snapshot = dict(schema='webshare-allowlist/1', approved_at=NOW, plan_id=71, monthly_price_usd=9.99,
                             owned_authorization=row(42, OLD), new_ip=NEW, exclusive_ip=True, additional_cost_usd=0)
        self.plan = dict(id=71, monthly_price=9.99, status='active', is_unlimited_ip_authorizations=True,
                         proxy_type='dedicated', updated_at=CREATED)
        self.rows = [row(3, OTHER), row(42, OLD)]
        self.current = NEW
        self.requests = []
        self.writes = []
        self.before = lambda request: None
        self.enterContext(patch.object(allow.time, 'time', return_value=allow._time(NOW) + 60))
        self.enterContext(patch.object(allow, '_ip', side_effect=lambda ip: ip in (OLD, NEW, OTHER)))
        self.prompt = self.enterContext(patch.object(allow.getpass, 'getpass', return_value=KEY))
        self.transport = self.enterContext(patch.object(allow.httpx, 'HTTPTransport',
                                                        return_value=httpx.MockTransport(self.respond)))

    def respond(self, request):
        path = request.url.path
        self.requests.append((request.method, path))
        self.assertEqual((request.url.scheme, request.url.host, request.url.port), ('https', 'proxy.webshare.io', None))
        self.assertEqual(request.headers.get('authorization'), 'Token ' + KEY)
        self.assertNotIn('cookie', request.headers)
        self.assertNotIn(KEY, str(request.url))
        if request.method != 'GET':
            self.writes.append((request.method, path))
        override = self.before(request)
        if override is not None:
            return override
        if path == PLAN:
            self.assertEqual(request.method, 'GET')
            return httpx.Response(200, json=self.plan)
        if path == AUTH + 'whatsmyip/':
            self.assertEqual(request.method, 'GET')
            self.assertFalse(request.url.query)
            return httpx.Response(200, json={'ip_address': self.current})
        self.assertEqual(request.url.params['plan_id'], '71')
        if path == AUTH and request.method == 'GET':
            self.assertEqual(request.url.params['page'], '1')
            return httpx.Response(200, json=dict(count=len(self.rows), next=None, previous=None, results=self.rows))
        if path == AUTH and request.method == 'POST':
            self.assertEqual(json.loads(request.content), {'ip_address': NEW})
            self.rows.append(dict(row(77, NEW), created_at=NOW))
            return httpx.Response(201, json=self.rows[-1])
        self.assertEqual(path, AUTH + '42/')
        if request.method == 'GET':
            return httpx.Response(200, json=self.rows[1])
        self.assertEqual(request.method, 'DELETE')
        self.rows.pop(1)
        return httpx.Response(204)

    def cli(self, *, apply=True, phrase=PHRASE, raw=None):
        self.path.write_text(json.dumps(self.snapshot) if raw is None else raw)
        self.path.chmod(0o600)
        out, err = io.StringIO(), Terminal()
        args = ['--snapshot', str(self.path)] + (['--apply'] if apply else [])
        with patch.object(allow.sys, 'stdin', Terminal(phrase)), redirect_stdout(out), redirect_stderr(err):
            code = allow.main(args)
        for marker in (KEY, OTHER, 'vendor-secret', str(self.path)):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        for address in (OLD, NEW):
            self.assertNotIn(address, out.getvalue())
        return code, json.loads(out.getvalue()), err.getvalue()

    def test_preview_and_cancel_have_no_side_effects(self):
        code, result, diff = self.cli(apply=False)
        self.assertEqual((code, result), (0, {'state': 'preview'}))
        self.assertIn('+ ' + NEW, diff)
        self.assertIn('- ' + OLD, diff)
        self.assertEqual(len(self.requests), 3)
        self.transport.assert_called_once_with(trust_env=False, retries=0)
        self.assertEqual(self.cli(phrase='yes\n')[1]['error'], 'cancelled')
        self.assertFalse(self.writes)

    def test_add_then_verify_then_delete_only_the_selected_id_and_verify_again(self):
        self.assertEqual(self.cli()[:2], (0, {'state': 'verified'}))
        self.assertEqual(self.writes, [('POST', AUTH), ('DELETE', AUTH + '42/')])
        self.assertEqual([r['id'] for r in self.rows], [3, 77])
        self.assertEqual(self.requests.count(('GET', AUTH)), 4)
        self.assertEqual(self.requests.count(('GET', AUTH + 'whatsmyip/')), 4)
        self.assertEqual(self.requests[-5:-3], [('GET', AUTH + '42/'), ('DELETE', AUTH + '42/')])

    def test_invalid_or_stale_approval_does_not_read_a_key(self):
        for changes in (dict(approved_at=CREATED), dict(approved_at='2035-01-01T00:00:00Z'),
                        dict(plan_id=True), dict(new_ip=OLD), dict(exclusive_ip=1),
                        dict(additional_cost_usd=False), dict(additional_cost_usd=1),
                        dict(additional_cost_usd=None), dict(url='https://invalid.invalid')):
            with self.subTest(changes=changes), patch.dict(self.snapshot, changes):
                self.assertEqual(self.cli()[0], 2)
        self.assertEqual(self.cli(raw='{"plan_id":1,"plan_id":2}')[0], 2)
        self.assertFalse(self.requests)
        self.prompt.assert_not_called()

    def test_missing_capacity_cost_change_or_wrong_plan_never_removes_first(self):
        for change in (dict(id=72), dict(status='cancelled'), dict(proxy_type='free'),
                       dict(is_unlimited_ip_authorizations=False), dict(is_unlimited_ip_authorizations=1),
                       dict(monthly_price=10.99), dict(monthly_price=None)):
            with self.subTest(change=change), patch.dict(self.plan, change):
                self.assertEqual(self.cli()[1]['error'], 'cost_unconfirmed')
        self.assertFalse(self.writes)

    def test_ownership_or_ip_changed_and_existing_destination(self):
        self.current = OTHER
        self.assertEqual(self.cli()[1]['error'], 'ip_changed')
        self.current = NEW
        self.rows[1]['created_at'] = NOW
        self.assertEqual(self.cli()[1]['error'], 'authorization_changed')
        self.rows[1] = row(42, OLD)
        self.rows.append(row(100, NEW))
        self.assertEqual(self.cli()[1]['error'], 'already_authorized')
        self.assertFalse(self.writes)

    def test_recheck_refuses_changed_list_and_incomplete_page_or_redirect(self):
        def changed(request):
            if len(self.requests) == 4:
                self.rows.append(row(5, NEW))
        self.before = changed
        self.assertEqual(self.cli()[1]['error'], 'state_changed')
        for reply in (httpx.Response(200, json=dict(count=2, results=self.rows, previous=None,
                                                   next='https://other.invalid')),
                      httpx.Response(302, headers={'location': 'https://other.invalid'}),
                      httpx.Response(429, text=KEY)):
            self.before = lambda req: reply if req.url.path == AUTH else None
            self.assertEqual(self.cli()[0], 2)
        self.assertFalse(self.writes)

    def test_ambiguous_add_never_triggers_cleanup_or_retry(self):
        def interrupted(request):
            if request.method == 'POST':
                raise httpx.ReadTimeout('vendor-secret')
        self.before = interrupted
        self.assertEqual(self.cli()[:2], (3, {'state': 'add_unconfirmed', 'error': 'unavailable'}))
        self.assertEqual(self.writes, [('POST', AUTH)])

    def test_changed_old_id_after_add_is_not_removed(self):
        self.before = lambda req: httpx.Response(200, json=row(42, OTHER)) if req.url.path == AUTH + '42/' else None
        self.assertEqual(self.cli()[:2], (3, {'state': 'added_no_delete', 'error': 'authorization_changed'}))
        self.assertEqual(self.writes, [('POST', AUTH)])

    def test_owner_snapshot_changed_during_confirmation_aborts_before_post(self):
        def intervene(snapshot):
            self.path.write_text(json.dumps(dict(snapshot, new_ip=OTHER), default=float))
            return True
        with patch.object(allow, '_confirm', side_effect=intervene):
            self.assertEqual(self.cli()[:2], (2, {'state': 'no_write', 'error': 'snapshot_changed'}))
        self.assertFalse(self.writes)

    def test_lost_connectivity_after_creation_does_not_remove_anything(self):
        def lost(request):
            if self.writes and request.method == 'GET':
                raise httpx.ReadError(KEY)
        self.before = lost
        self.assertEqual(self.cli()[:2], (3, {'state': 'add_unconfirmed', 'error': 'unavailable'}))
        self.assertEqual(self.writes, [('POST', AUTH)])
        self.assertEqual([r['id'] for r in self.rows], [3, 42, 77])

    def test_ambiguous_commands_do_not_read_a_key_or_echo_paths(self):
        for extra in (['--app'], ['--apply', '--apply'], ['--snapshot', KEY], ['--api-key', KEY]):
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(allow.main(['--snapshot', str(self.path), *extra]), 2)
            self.assertEqual(json.loads(output.getvalue()), dict(state='no_write', error='invalid_arguments'))
        self.prompt.assert_not_called()
        self.assertFalse(self.requests)

    def test_lost_confirmation_after_delete_never_retries(self):
        def gone(request):
            if len(self.writes) == 2 and request.method == 'GET':
                raise httpx.ConnectError('vendor-secret')
        self.before = gone
        self.assertEqual(self.cli()[:2], (3, {'state': 'removal_unconfirmed', 'error': 'unavailable'}))
        self.assertEqual(self.writes, [('POST', AUTH), ('DELETE', AUTH + '42/')])


class AddressTests(unittest.TestCase):
    def test_only_canonical_public_unicast_ipv4(self):
        for value in (None, True, 12, '127.0.0.1', '192.0.2.1', '::1', '10.0.0.1',
                      '169.254.1.1', '224.0.0.1', 'a.invalid', '0.0.0.0/0', '1.2.3.4:80'):
            self.assertFalse(allow._ip(value))
