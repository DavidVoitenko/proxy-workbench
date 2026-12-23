"""Same-machine subscription server on an ephemeral loopback port. Synthetic data only."""
from contextlib import closing, redirect_stderr
import http.client
import io
import json
import logging
import os
from pathlib import Path
import pickle
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.base import secrets
from proxy_workbench.vpn.sharing import grants as vpn_grants, server as vpn_subscription
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


HOST = 'hidden-endpoint.invalid'
TEXT = f'https://private-user:private-password@{HOST}:8080\nsocks5h://user2:password2@another.invalid:1080'
TARGET = 'https://service.invalid/ready'
SECRETS = ('private-password', 'password2', 'private-user', 'user2')


def selection(rows):
    return [{k: item[k] for k in ('id', 'revision', 'storage')} for item in rows]


class Ticks:
    def __init__(self):
        self.value = 1000.0

    def __call__(self):
        return self.value


class SubscriptionTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.vault = secrets.MemoryVault()
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: self.vault)))
        self.desk._db['system'] = personal._connect(':memory:')
        self.now = time.time()
        self.ticks = Ticks()
        self.subs = self.make()
        plan = self.desk.handle('preview', {'text': TEXT})
        result = self.desk.handle('import', dict(ticket=plan['ticket'], storage='session', provider='Demo'))
        self.items = [row for row in result['items'] if row['storage'] == 'session']
        for item in self.items:
            self.record(item)
        # Reading a subscription must never start checks, sync or desk actions.
        for name in ('handle', 'start'):
            self.enterContext(patch.object(self.desk, name, side_effect=AssertionError('desk action on read')))
        self.enterContext(patch.object(self.desk.sync, 'start', create=True,
                                       side_effect=AssertionError('provider sync on read')))

    def make(self):
        subs = vpn_subscription.Subscriptions(self.desk, clock=lambda: self.now, monotonic=self.ticks)
        self.addCleanup(subs.close)
        return subs

    def record(self, item, *, age=1):
        conn = self.desk._db[item['storage']]
        at = self.now - age
        self.assertTrue(personal_history.record(conn, item['id'], item['revision'], TARGET, 'passed', 15.5, at,
                                                country='DE'))
        conn.execute('UPDATE personal SET checked_at=?, status=?, country=?, latency_ms=? WHERE id=?',
                     (at, 'passed', 'DE', 15.5, item['id']))

    def issue(self, subs=None, *, kind='sing-box', ttl=3600, **flags):
        return (subs or self.subs).issue(selection(self.items), kind=kind, ttl=ttl, confirm=True, **flags)

    def code(self, call, *args, **kwargs):
        with self.assertRaises(VpnError) as caught:
            call(*args, **kwargs)
        return caught.exception.code

    def request(self, url, *, method='GET', path=None, host=None, headers=()):
        parts = urlsplit(url)
        conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=5)
        try:
            conn.putrequest(method, parts.path if path is None else path, skip_host=True,
                            skip_accept_encoding=True)
            conn.putheader('Host', parts.netloc if host is None else host)
            for name, value in headers:
                conn.putheader(name, value)
            conn.endheaders()
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def assert_private_headers(self, headers):
        self.assertEqual(headers['Cache-Control'], 'no-store, max-age=0')
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertFalse([name for name in headers if name.lower().startswith('access-control')])
        self.assertNotIn('Location', headers)
        self.assertNotIn('Set-Cookie', headers)

    # -- owner action -----------------------------------------------------

    def test_nothing_opens_before_an_explicit_strictly_confirmed_issue(self):
        self.assertEqual(self.subs.status(), dict(listening=False, port=None, closed=False, store='not_created',
                                                  rate_limited=False, served=[]))
        request = selection(self.items)
        for confirm in (False, None, 1, 'true', [True]):
            self.assertEqual(self.code(self.subs.issue, request, kind='links', ttl=3600, confirm=confirm),
                             'confirmation_required')
        for flags in (dict(include_credentials=True), dict(include_credentials=True, confirm_credentials=False),
                      dict(include_credentials=1, confirm_credentials=True),
                      dict(include_credentials=True, confirm_credentials='yes'),
                      dict(include_credentials=None)):
            self.assertEqual(self.code(self.subs.issue, request, kind='links', ttl=3600, confirm=True, **flags),
                             'confirmation_required')
        for kind in ('clash-extra', 'LINKS', None, b'links'):
            self.assertEqual(self.code(self.subs.issue, request, kind=kind, ttl=3600, confirm=True), 'invalid_kind')
        self.assertFalse((self.home / 'vpn-grants').exists())
        self.assertFalse(self.subs.status()['listening'])

    def test_undeliverable_selection_creates_no_grant_and_no_listener(self):
        ghost = [dict(id='acc_' + '0' * 24, revision=1, storage='session')]
        self.assertEqual(self.code(self.subs.issue, ghost, kind='links', ttl=3600, confirm=True), 'invalid_selection')
        moved = [dict(selection(self.items)[0], revision=2)]
        self.assertEqual(self.code(self.subs.issue, moved, kind='links', ttl=3600, confirm=True), 'invalid_selection')
        self.assertEqual(self.code(self.issue, ttl=10), 'invalid_ttl')
        status = self.subs.status()
        self.assertFalse(status['listening'])
        self.assertEqual(vpn_grants.GrantStore(self.home).status()['grants'], [])

    def test_clash_and_base64_follow_the_same_explicit_credential_policy(self):
        import base64
        for private in (False, True):
            settings = dict(include_credentials=private, confirm_credentials=private)
            for kind in ('clash', 'base64'):
                issued = self.issue(kind=kind, **settings)
                code, headers, body = self.request(issued['url'])
                self.assertEqual(code,200)
                self.assert_private_headers(headers)
                self.assertEqual(headers['profile-title'],'Proxy Workbench')
                if kind=='clash':
                    data = json.loads(body)
                    self.assertFalse(data['allow-lan'])
                    self.assertFalse({'secret','external-controller','mixed-port','tun'} & data.keys())
                    self.assertEqual(data['rules'],['NETWORK,UDP,REJECT','MATCH,Personal'])
                    self.assertEqual(len(data['proxies']),len(self.items))
                    self.assertEqual(any('password' in p for p in data['proxies']),private)
                else:
                    plain = self.issue(kind='links', **settings)
                    self.assertEqual(base64.b64decode(body.strip(), validate=True), self.request(plain['url'])[2])

    def test_issue_serves_the_approved_profile_on_loopback_only_without_credentials(self):
        answer = self.issue()
        self.assertEqual(set(answer), {'grant', 'url'})
        url = answer['url']
        parts = urlsplit(url)
        self.assertEqual(parts.scheme, 'http')
        self.assertEqual(parts.hostname, '127.0.0.1')
        self.assertRegex(parts.path, r'^/sub/pwg_[A-Za-z0-9_-]{43}$')
        self.assertEqual(self.subs._server.socket.getsockname()[0], '127.0.0.1')
        self.assertEqual(answer['grant']['state'], 'active')
        self.assertEqual(answer['grant']['selection'], sorted(selection(self.items), key=lambda r: r['id']))
        token = parts.path.rsplit('/', 1)[1]
        for _ in range(2):  # a client refreshes the same address
            status, headers, body = self.request(url)
            self.assertEqual(status, 200)
            self.assert_private_headers(headers)
            self.assertEqual(headers['Content-Type'], 'application/json')
            self.assertEqual(headers['profile-update-interval'], '1')
            document = json.loads(body)
            self.assertEqual(document['outbounds'][0]['tag'], 'Personal')
            self.assertEqual(len(document['outbounds']), 3)
            for marker in SECRETS:
                self.assertNotIn(marker.encode(), body)
        status = self.subs.status()
        self.assertTrue(status['listening'])
        self.assertEqual(status['port'], parts.port)
        self.assertEqual(status['served'][0]['grant']['uses'], 2)
        self.assertEqual((status['served'][0]['kind'], status['served'][0]['credentials']), ('sing-box', False))
        text = json.dumps(status) + repr(self.subs)
        for marker in (token, url, token[4:20], '127.0.0.1', HOST):
            self.assertNotIn(marker, text)
        with self.assertRaises(TypeError):
            pickle.dumps(self.subs)
        self.assertEqual(repr(self.subs), 'Subscriptions(<private>)')

    def test_credentials_need_both_flags_and_links_kind(self):
        url = self.issue(kind='links', include_credentials=True, confirm_credentials=True)['url']
        status, headers, body = self.request(url)
        self.assertEqual(status, 200)
        self.assertEqual(headers['Content-Type'], 'text/plain; charset=utf-8')
        lines = body.decode().splitlines()
        self.assertEqual(len(lines), 2)
        for marker in SECRETS:
            self.assertIn(marker, body.decode())
        plain = self.issue(kind='links', include_credentials=False, confirm_credentials=True)['url']
        body = self.request(plain)[2].decode()
        self.assertEqual(len(body.splitlines()), 2)
        for marker in SECRETS:
            self.assertNotIn(marker, body)
        # One listener serves every grant of this session.
        self.assertEqual(urlsplit(url).port, urlsplit(plain).port)

    # -- HTTP guards ------------------------------------------------------

    def test_host_origin_path_and_method_guards_without_cors_or_redirect(self):
        url = self.issue()['url']
        port = urlsplit(url).port
        path = urlsplit(url).path
        for host in ('localhost:%d' % port, '127.0.0.1', 'evil.invalid', '127.0.0.1:%d.evil' % port, ''):
            status, headers, body = self.request(url, host=host)
            self.assertEqual((status, body), (403, b''))
            self.assert_private_headers(headers)
        status, _, body = self.request(url, headers=[('Host', '127.0.0.1:%d' % port)])
        self.assertEqual((status, body), (403, b''))  # duplicate Host
        status, _, body = self.request(url, headers=[('Origin', 'http://evil.invalid')])
        self.assertEqual((status, body), (403, b''))
        for other in (path + '?format=clash', path + '/', path[:-1], '/sub/', '/', '/SUB' + path[4:],
                      f'http://127.0.0.1:{port}{path}', path.replace('pwg_', 'pwg-')):
            status, headers, body = self.request(url, path=other)
            self.assertEqual((status, body), (404, b''), other)
            self.assert_private_headers(headers)
        for method in ('POST', 'PUT', 'DELETE', 'OPTIONS', 'HEAD', 'PATCH', 'TRACE'):
            status, headers, body = self.request(url, method=method,
                                                 headers=[('Origin', 'http://127.0.0.1'),
                                                          ('Access-Control-Request-Method', 'GET')])
            self.assertEqual((status, body), (405, b''))
            self.assertEqual(headers['Allow'], 'GET')
            self.assert_private_headers(headers)
        with socket.create_connection(('127.0.0.1', port), timeout=5) as raw:
            raw.sendall(b'GET /sub/<script>secret-echo HTTP/9.9\r\n\r\n')
            reply = raw.recv(4096)
        self.assertTrue(reply.startswith(b'HTTP/1.0 400') or reply.startswith(b'HTTP/1.1 400'))
        self.assertNotIn(b'secret-echo', reply)
        self.assertNotIn(b'Python', reply)
        self.subs._failures.clear()
        self.assertEqual(self.request(url)[0], 200)

    def test_failures_are_rate_limited_even_for_a_valid_token(self):
        url = self.issue()['url']
        bogus = '/sub/pwg_' + 'A' * 43
        for _ in range(vpn_subscription.FAIL_LIMIT):
            self.assertEqual(self.request(url, path=bogus)[0], 404)
        status, headers, body = self.request(url)
        self.assertEqual((status, body), (429, b''))
        self.assertEqual(headers['Retry-After'], str(int(vpn_subscription.FAIL_WINDOW)))
        self.assertTrue(self.subs.status()['rate_limited'])
        self.ticks.value += vpn_subscription.FAIL_WINDOW
        self.assertEqual(self.request(url)[0], 200)
        self.assertFalse(self.subs.status()['rate_limited'])

    def test_no_url_token_or_address_reaches_logs_or_stderr(self):
        records = []
        handler = logging.Handler(logging.DEBUG)
        handler.emit = records.append
        root = logging.getLogger()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        level = root.level
        root.setLevel(logging.DEBUG)
        self.addCleanup(root.setLevel, level)
        captured = io.StringIO()
        with redirect_stderr(captured):
            url = self.issue()['url']
            self.request(url)
            self.request(url, host='evil.invalid')
            self.request(url, path=urlsplit(url).path + '?x=1')
            self.subs.revoke(self.subs.status()['served'][0]['grant']['id'])
            self.request(url)
        token = urlsplit(url).path.rsplit('/', 1)[1]
        output = captured.getvalue() + ''.join(record.getMessage() for record in records)
        for marker in (token, '/sub/', '127.0.0.1', HOST):
            self.assertNotIn(marker, output)
        journal = json.dumps(vpn_grants.GrantStore(self.home).journal(vpn_grants.JOURNAL_MAX))
        self.assertNotIn(token, journal)

    # -- lifecycle ----------------------------------------------------------

    def test_revoke_takes_effect_on_the_next_request(self):
        answer = self.issue()
        self.assertEqual(self.request(answer['url'])[0], 200)
        summary = self.subs.revoke(answer['grant']['id'])
        self.assertEqual(summary['state'], 'revoked')
        self.assertEqual(self.request(answer['url'])[0], 404)
        self.assertEqual(self.subs.status()['served'], [])
        self.assertEqual(self.subs.revoke(answer['grant']['id'])['state'], 'revoked')
        self.assertEqual(self.code(self.subs.revoke, 'grt_unknown'), 'unknown_grant')

    def test_expiry_and_a_new_revision_end_the_grant_for_good(self):
        expiring = self.issue(ttl=60)
        self.now += 61
        self.assertEqual(self.request(expiring['url'])[0], 404)
        self.now -= 61  # a clock rollback cannot revive it
        self.assertEqual(self.request(expiring['url'])[0], 404)
        self.now += 61
        stale = self.issue()
        # The owner rotates a password; the checked new revision is live.
        rotated = personal.PersonalDesk.handle(self.desk, 'rotate', dict(ids=[self.items[0]['id']],
                                                                         password='replacement-password'))
        updated, = [row for row in rotated['items'] if row['id'] == self.items[0]['id']]
        self.assertEqual(updated['revision'], 2)
        self.record(updated)
        self.assertEqual(self.request(stale['url'])[0], 404)
        self.assertEqual(self.request(stale['url'])[0], 404)
        states = {row['id']: row['state'] for row in vpn_grants.GrantStore(self.home).status()['grants']}
        self.assertEqual(states[expiring['grant']['id']], 'revoked')
        self.assertEqual(states[stale['grant']['id']], 'stale')
        self.assertEqual(self.subs.status()['served'], [])

    def test_locked_vault_or_unchecked_access_is_not_reenabled_by_unlocking(self):
        locked = self.issue()
        self.desk._session.lock()
        self.assertEqual(self.request(locked['url'])[0], 404)
        self.desk._session.unlock()
        self.assertEqual(self.request(locked['url'])[0], 404)
        old = self.issue()
        self.now += vpn_personal_max_age()
        self.assertEqual(self.request(old['url'])[0], 404)
        for item in self.items:
            self.record(item)
        self.assertEqual(self.request(old['url'])[0], 404)
        fresh = self.issue()
        self.assertEqual(self.request(fresh['url'])[0], 200)

    def test_closed_desk_stops_the_service(self):
        answer = self.issue()
        port = urlsplit(answer['url']).port
        self.desk.close()
        self.assertEqual(self.request(answer['url'])[0], 404)
        status = self.subs.status()
        self.assertTrue(status['closed'])
        self.assertFalse(status['listening'])
        self.assertEqual(self.code(self.issue), 'closed')
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', port), timeout=2).close()
        grant = vpn_grants.GrantStore(self.home).status()['grants'][0]
        self.assertEqual(grant['state'], 'revoked')

    def test_close_revokes_and_a_new_instance_never_serves_earlier_tokens(self):
        first = self.issue()
        url = first['url']
        port = urlsplit(url).port
        self.subs.close()
        self.subs.close()
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', port), timeout=2).close()
        self.assertEqual(self.code(self.issue), 'closed')
        reopened = self.make()
        self.assertFalse(reopened.status()['listening'])
        second = self.issue(reopened)
        new_port = urlsplit(second['url']).port
        old_path = urlsplit(url).path
        self.assertEqual(self.request(second['url'], path=old_path)[0], 404)
        self.assertEqual(self.request(second['url'])[0], 200)
        states = {row['id']: row['state'] for row in vpn_grants.GrantStore(self.home).status()['grants']}
        self.assertEqual(states[first['grant']['id']], 'revoked')
        self.assertEqual(states[second['grant']['id']], 'active')
        self.assertNotEqual(port, None)
        self.assertEqual(reopened.status()['port'], new_port)

    def test_grant_store_failure_ends_the_grant(self):
        answer = self.issue()
        target = self.home / 'vpn-grants' / 'grants.sqlite3'
        # Windows chmod cannot make a file world-readable. A second link
        # also makes this real store unsafe until the link is removed.
        if os.name == 'nt':
            alias = self.home / 'grant-store-link'
            alias.hardlink_to(target)
        else:
            target.chmod(0o644)
        self.assertEqual(self.request(answer['url'])[0], 404)
        if os.name == 'nt':
            alias.unlink()
        else:
            target.chmod(0o600)
        self.assertEqual(self.request(answer['url'])[0], 404)
        self.assertEqual(self.subs.status()['served'], [])

    def test_concurrent_requests_and_revoke(self):
        answer = self.issue()
        results = []

        def fetch():
            results.append(self.request(answer['url'])[0])

        workers = [threading.Thread(target=fetch) for _ in range(6)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(10)
        self.assertEqual(results, [200] * 6)
        self.subs.revoke(answer['grant']['id'])
        self.assertEqual(self.request(answer['url'])[0], 404)


def vpn_personal_max_age():
    from proxy_workbench.vpn.personal import MAX_AGE
    return MAX_AGE


if __name__ == '__main__':
    unittest.main()
