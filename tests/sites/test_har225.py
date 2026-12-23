"""Signed GET diagnostics through Desktop, a running loopback group and a temporary TLS origin."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import ssl
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.gateway import server as gateway
from proxy_workbench.sites import owner_fetch_har as har, web_bot_auth
from tests.sites import test_owner_har171 as fixture, test_owner_har183 as client, test_web_bot_https as wire


async def refuse_connect(self, writer, *args):
    writer.write(b'HTTP/1.1 503 private-proxy\r\nRetry-After: 232\r\nProxy-Authenticate: private-proxy\r\n'
                 b'Content-Length: 0\r\nConnection: close\r\n\r\n')
    await writer.drain()
    return True


def service_headers(handler):
    handler.send_header('Retry-After', 'private-data, 104')
    handler.send_header('Retry-After', '83')
    super(fixture._Origin, handler).end_headers()


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class Diagnostics(unittest.TestCase):
    setUp = client.OwnerHarClient.setUp
    cli = client.OwnerHarClient.cli
    post = fixture.OwnerHAR.post

    def offline(self, expected, *options):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(list(map(str, options)))
        self.assertEqual(code, expected, err.getvalue())
        for word in (self.target, self.body['group'], self.capability, str(self.home), 'secret-marker'):
            self.assertNotIn(word, out.getvalue() + err.getvalue())
        if code == 2:
            self.assertEqual(out.getvalue(), '')
            self.assertIn('error:', err.getvalue())
            return
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue())

    def review(self, expected, *paths):
        return self.offline(expected, 'owner-har', '--review-failures', *paths)

    def check_private(self, path):
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        raw = path.read_text()
        for secret in ('secret', 'private', self.target, self.body['group'], self.capability, 'probe-a',
                       'health', '192.0.2.77', '127.0.0.1', wire.PASSWORD, 'Signature', 'Set-Cookie',
                       'Proxy-Authenticate', self.directory['keys'][0]['kid'], 'delivery_id', 'client_session'):
            self.assertNotIn(secret, raw)
        return json.loads(raw)

    def test_proxy_then_service_503_offline_longest_deadline(self):
        with patch.object(gateway.Gateway, '_http_policy_refusal', refuse_connect):
            proxy, err = self.cli(1, self.before, '--diagnostics')
        self.assertEqual((proxy['source'], proxy['status'], proxy['retry_after']), ('proxy', 503, 232))
        self.assertIn('Retry-After: 232', err)
        self.assertFalse(self.server.tunnels or self.server.requests)
        self.server.answers = [(503, b'private-service')]
        with patch.object(fixture._Origin, 'end_headers', service_headers):
            site, err = self.cli(1, self.after, '--diagnostics')
        self.assertEqual((site['source'], site['status'], site['retry_after']), ('service', 503, 104))
        self.assertIn('Retry-After: 104', err)
        docs = [self.check_private(path) for path in (self.before, self.after)]
        for doc, method, seconds in zip(docs, ('CONNECT', 'GET'), (232, 104)):
            item, = doc['log']['entries']
            self.assertEqual(item['request']['method'], method)
            self.assertEqual(item['response']['headers'], [dict(name='Retry-After', value=str(seconds))])
        first, second = [doc['log']['entries'][0]['_observedAt'] for doc in docs]
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        (_, fields), = self.server.requests
        self.assertTrue(verifier.verify('GET', self.target, list(fields.items())))
        blocked = self.home / 'blocked.har'
        self.assertIn('Desktop HTTP 429', self.cli(2, blocked, '--diagnostics'))
        self.assertFalse(blocked.exists())
        self.header.unlink()
        with patch('proxy_workbench.sites.owner_fetch_cli.httpx.stream', side_effect=AssertionError):
            with patch.object(har.time, 'time', return_value=second + 5.2):
                report = self.review(1, self.before, self.after)
            self.assertEqual(report['changes'], [dict(recording=2, fields=['source', 'retry_after'])])
            self.assertEqual(report['failures'], [1, 2])
            self.assertEqual(report['recorded_pause'], 'active')
            self.assertEqual(report['remaining_seconds'], dict(proxy=first + 232 - second - 5, service=99))
            self.assertEqual(report['retry_after'], first + 232 - second - 5)
            with patch.object(har.time, 'time', return_value=second + 250):
                elapsed = self.review(1, self.before, self.after)
            self.assertEqual((elapsed['recorded_pause'], elapsed['retry_after']), ('elapsed', 0))
            diff = self.offline(1, 'har-compare', '--domain', 'owner.invalid',
                                '--before', self.before, '--after', self.after)
            self.assertEqual((diff['totals']['removed'], diff['totals']['added']), (1, 1))
            self.assertNotIn(docs[0]['log'][har.SCOPE_FIELD], json.dumps([report, diff]))
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (1, 1))

    def test_statuses_including_no_response_and_fallback_pause(self):
        cases = ((200, b'ok', 'success'), (200, b'truncated', 'fetch_failed'), (0, b'', 'fetch_failed'),
                 (403, b'private', 'forbidden'), (407, b'private', 'proxy_authentication_required'),
                 (429, b'private', 'too_many_requests'))
        paths = []
        self.server.answers = [(status, data) for status, data, _ in cases]
        for index, (status, _, reason) in enumerate(cases):
            path = self.home / f'record{index}.har'
            row, _ = self.cli(int(index > 0), path, '--diagnostics')
            self.assertEqual((row['status'], row['diagnosis']), (status, reason))
            self.assertEqual(row['source'], 'service' if status else 'unknown')
            self.assertEqual(row['retry_after'], 60 if status == 429 else 0)
            self.check_private(path)
            paths.append(path)
        self.assertEqual(self.review(0, paths[0])['recorded_pause'], 'unobserved')
        self.assertEqual(self.review(1, *paths)['failures'], [2, 3, 4, 5, 6])
        self.assertEqual(len(self.server.requests), len(cases))

    def test_strict_scope_layout_permission_and_no_mixed_modes(self):
        for changes in (dict(har_diagnostics=1), dict(record_har=False), dict(retries=1),
                        dict(save_session=True), dict(compare_group='b' * 16), dict(repeat_scope='a' * 64)):
            body = dict(record_har=True, har_diagnostics=True, preset='health')
            body.update(changes)
            self.assertEqual(self.post(**body).status_code, 400)
        self.cli(2, self.before, '--diagnostics', '--timeline')
        self.cli(2, self.before, '--diagnostics', '--save-session', str(self.after))
        self.review(2, self.before, '--confirm-get')
        self.assertFalse(self.server.tunnels)
        self.server.answers *= 3
        self.cli(0, self.before, '--diagnostics')
        self.cli(0, self.after, '--diagnostics', args=['page' if a == 'health' else a for a in self.args])
        self.review(2, self.before, self.after)
        self.review(2, self.before, self.before)
        self.review(2, *[self.before] * 101)
        regular = self.home / 'regular.har'
        self.cli(0, regular)
        self.review(2, regular)
        self.before.chmod(0o644)
        self.review(2, self.before)
        self.before.chmod(0o600)
        for mutate in (lambda r: r.update(_observedAt=True),
                       lambda r: r['request'].update(method='CONNECT'),
                       lambda r: r['response'].update(headers=[dict(name='Cookie', value='secret-marker')]),
                       lambda r: r['response'].update(status=503),
                       lambda r: r['response']['content'].update(text='secret-marker')):
            doc = self.check_private(self.before)
            mutate(doc['log']['entries'][0])
            self.after.write_text(json.dumps(doc))
            self.review(2, self.after)
        self.assertEqual(len(self.server.requests), 3)

    def test_pause_must_be_canonical_and_match_desktop_header(self):
        self.server.answers = [(429, b'private-service')]
        with patch.object(fixture._Origin, 'end_headers', service_headers):
            reply = self.post(record_har=True, har_diagnostics=True, preset='health')
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers['retry-after'], '104')
        with patch('proxy_workbench.sites.owner_fetch_cli._post', return_value=(reply.content, 60)):
            self.assertIn('inconsistent', self.cli(2, self.before, '--diagnostics'))
        self.assertFalse(self.before.exists())
        self.before.write_bytes(reply.content)
        self.before.chmod(0o600)
        self.assertEqual(self.review(1, self.before)['recordings'][0]['retry_after'], 104)
        for value in ('059', '59', '0', False, 104, '104, 105', 'secret-marker', '1' * 13):
            doc = reply.json()
            doc['log']['entries'][0]['response']['headers'][0]['value'] = value
            self.before.write_text(json.dumps(doc))
            self.review(2, self.before)
        self.assertEqual(len(self.server.requests), 1)

    def test_tls_failure_and_group_change_are_not_recordings(self):
        with patch.object(ssl, 'create_default_context', return_value=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            self.cli(2, self.before, '--diagnostics')
        self.assertFalse(self.server.requests)
        self.assertFalse(self.before.exists())
        manager = self.desktop.app.groups()
        verify = manager.verify_listener_binding
        def current(bound):
            return not self.server.requests and verify(bound)

        with patch.object(manager, 'verify_listener_binding', side_effect=current):
            self.assertIn('409', self.cli(2, self.after, '--diagnostics'))
        self.assertFalse(self.after.exists())
        self.assertEqual(len(self.server.requests), 1)
