"""One approved, de-identified exchange on the loopback TLS fixture."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch, owner_fetch_cli, owner_fetch_har, web_bot_auth
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites import test_history201 as fixture, test_otel217 as plain
from tests.sites import test_web_bot_https as wire

SETTING = 'PROXY_WORKBENCH_FETCH_HAR_EXCHANGE'
FLAGS = ['--exchange', *fixture.FLAGS]


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class PrivateExchange(unittest.TestCase):
    cli = fixture.TestVerifiedHistory.cli
    post = fixture.TestVerifiedHistory.post

    def setUp(self):
        self.enterContext(patch.dict(os.environ, {SETTING: '1'}))
        fixture.TestVerifiedHistory.setUp(self)
        self.manager = self.desktop.app.groups()
        self.bound = self.manager.fetch_binding(self.body['group'])
        self.service = self.desktop.app.owner_fetch
        self.options = dict(record_har=True, preset='health', har_exchange=True,
                            confirm_get=True, fixture_sha256=fixture.DIGEST)

    def review(self, code, digest, *flags):
        argv = ['owner-har', '--review-exchange', str(self.before), digest, *flags]
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err, \
                patch.object(owner_fetch_cli, '_post', side_effect=AssertionError('offline only')):
            result = __main__.main(argv)
        self.assertEqual(result, code, err.getvalue())
        if code == 2:
            self.assertEqual(out.getvalue(), '')
            for secret in ('secret-marker', digest, str(self.home), self.target):
                self.assertNotIn(secret, err.getvalue())
            return
        self.assertFalse(err.getvalue())
        return json.loads(out.getvalue())

    def test_wire_matches_private_har_and_offline_review(self):
        report, errors = self.cli(0, self.before, *FLAGS)
        self.assertEqual(errors, '')
        raw = self.before.read_bytes()
        self.assertLessEqual(len(raw), owner_fetch_har.MAX_HAR_BYTES)
        self.assertEqual(self.before.stat().st_mode & 0o777, 0o600)
        digest = hashlib.sha256(raw).hexdigest()
        self.assertEqual(report['har_sha256'], digest)
        with patch.dict(os.environ, {}, clear=True):
            review = self.review(0, digest, *fixture.FLAGS)
        log = json.loads(raw)['log']
        item, = log['entries']
        self.assertEqual(len(self.server.tunnels), 1)
        (path, headers), = self.server.requests
        self.assertEqual(path, '/ready')
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.assertTrue(verifier.verify('GET', self.target, list(headers.items())))
        fields = httpx.Headers(headers)
        self.assertEqual(item['request']['headers'], [
            dict(name=k, value=fields[k]) for k in ('Accept', 'Accept-Language', 'Accept-Encoding')])
        self.assertEqual(item['request']['bodySize'], 0)
        self.assertEqual(item['response']['content']['text'].encode(), fixture.BODY)
        self.assertEqual(item['response']['headers'][-1], dict(name='Cache-Control', value='no-store'))
        self.assertEqual(review['transfer_bytes'], review['response_header_bytes'] + len(fixture.BODY))
        for field in ('request', 'response', 'timings'):
            self.assertEqual(review[field], item[field])
        self.assertEqual(review['route'], item['_workbenchRoute'])
        self.assertEqual(review['route']['protocol'], 'http')
        self.assertEqual(review['route']['source'], 'live_tunnel')
        self.assertRegex(review['route']['tag'], '^[0-9a-f]{32}$')
        self.assertEqual(review['redaction']['requestHeadersOmitted'], len(headers) - 3)
        self.assertEqual(review['redaction']['responseHeadersOmitted'], 3)
        self.assertIn('signing_fields', review['redaction']['excluded'])
        for secret in (self.target, '/ready', self.capability, self.body['group'], self.bound.route_binding,
                       self.directory['keys'][0]['kid'], '127.0.0.1', 'probe-a', fixture.DIGEST, 'private-reason',
                       *(fields[name] for name in wire.SIGNATURE_HEADERS)):
            self.assertNotIn(secret, raw.decode() + repr(review) + repr(report))
        self.assertNotIn(log[owner_fetch_har.SCOPE_FIELD], repr(review))
        self.assertNotIn('database', repr(report))

    def test_one_text_get_without_comparison(self):
        self.enterContext(patch.object(tls, '_EchoHandler', plain._Origin))
        self.server.verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.server.answers = [(200, plain.BODY, [plain.CONSENT])]
        with patch.dict(os.environ, {plain.SETTING: plain.PIN, 'PROXY_WORKBENCH_FETCH_PRESETS':
                                    '{"health":{"language":"en","accept":"text/plain"}}'}):
            self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.home / 'desktop')
        flags = ['--text-sha256', plain.PIN]
        report, _ = self.cli(0, self.before, '--exchange', *flags)
        review = self.review(0, report['har_sha256'], *flags)
        self.assertEqual(review['response']['content']['text'].encode(), plain.BODY)
        self.review(2, report['har_sha256'], '--fixture-sha256', plain.PIN)
        self.assertIn('403', self.cli(2, self.after, '--exchange', *flags))
        self.assertEqual(len(self.server.requests), 1)

    def test_missing_permissions_mixed_modes_and_wrong_scope_never_contact_service(self):
        for flags in ([], [*fixture.FLAGS, '--text-sha256', plain.PIN], [*fixture.FLAGS, '--fixture-log'],
                      [*fixture.FLAGS, '--monitor'], [*fixture.FLAGS, '--save-session', str(self.after)],
                      [*fixture.FLAGS, '--compare-group', 'f' * 16], [*fixture.FLAGS, '--timeline']):
            self.cli(2, self.before, '--exchange', *flags)
        self.cli(2, self.before, *FLAGS, args=self.args[:-1])
        for changes in (dict(_allow_har=False), dict(_allow_exchange=False), dict(_fixture_sha256=None)):
            with patch.multiple(self.service, **changes):
                self.assertIn('403', self.cli(2, self.before, *FLAGS))
        for changes in (dict(confirm_get=1), dict(har_exchange=1), dict(record_har=False), dict(headers={}),
                        dict(remember_exit_ip=False), dict(compare_group='f' * 16), dict(fixture_log=[]),
                        dict(retries=1), dict(har_monitor='append'), dict(text_sha256=plain.PIN)):
            self.assertEqual(self.post(**dict(self.options, **changes)).status_code, 400)
        for changes in (dict(url=self.target + '/other'), dict(group='f' * 16), dict(preset='page'),
                        dict(fixture_sha256='0' * 64)):
            self.assertEqual(self.post(**dict(self.options, **changes)).status_code, 403)
        self.assertFalse(self.before.exists() or self.server.tunnels)

    def test_route_observation_is_required_only_for_exchange(self):
        for endpoint in (None, 'http://guest:secret-marker@127.0.0.1:8888', 'http://127.0.0.1:8080/?secret'):
            with patch.object(self.bound.listener, 'tunnel_endpoint', return_value=endpoint):
                self.assertIn('502', self.cli(2, self.before, *FLAGS))
        self.assertFalse(self.server.requests or self.before.exists())
        with patch.object(self.bound.listener, 'tunnel_endpoint', side_effect=AssertionError('unexpected lookup')):
            self.cli(0, self.before, *fixture.FLAGS)
        self.assertNotIn('_workbenchRoute', self.before.read_text())
        self.review(2, hashlib.sha256(self.before.read_bytes()).hexdigest(), *fixture.FLAGS)

    def test_changed_listener_changes_route_tag(self):
        self.server.answers *= 3
        first = self.post(**self.options).json()['log']['entries'][0]['_workbenchRoute']
        self.assertEqual(self.post(**self.options).json()['log']['entries'][0]['_workbenchRoute'], first)
        for action in ('stop', 'start'):
            self.manager.action(dict(action=action, id=self.body['group']))
        after = self.post(**self.options).json()['log']['entries'][0]['_workbenchRoute']
        self.assertNotEqual(after['tag'], first['tag'])

    def test_late_request_changes_do_not_reach_the_service(self):
        original = httpx.AsyncClient.send

        async def change(client, request, **kwargs):
            if mutation == 'path':
                request.url = request.url.copy_with(path='/different')
            elif mutation == 'method':
                request.method = 'POST'
            else:
                request.headers[mutation] = 'secret-marker'
            return await original(client, request, **kwargs)

        with patch.object(httpx.AsyncClient, 'send', change):
            for mutation in ('path', 'method', 'Authorization', 'User-Agent', 'Accept-Language', 'Signature'):
                self.assertIn('502', self.cli(2, self.before, *FLAGS))
        self.assertFalse(self.server.requests or self.before.exists())

    def test_service_consent_body_headers_and_pause(self):
        self.server.answers = [
            (200, fixture.BODY, []), (200, fixture.BODY, [fixture.CONSENT, fixture.CONSENT]),
            (200, fixture.BODY, [fixture.CONSENT, ('Set-Cookie', 'secret-marker')]),
            (200, fixture.BODY, [fixture.CONSENT, ('X-Private', 'secret-marker')]),
            (200, fixture.BODY, [fixture.CONSENT, ('Server', 'secret-marker')]),
            (200, b'{"ok":false}', [fixture.CONSENT]), (302, fixture.BODY, [fixture.CONSENT]),
            (429, b'', [('Retry-After', '120')])]
        count = len(self.server.answers)
        for _ in range(count):
            error = self.cli(2, self.before, *FLAGS)
            self.assertIn('502', error)
        self.assertIn('Retry-After:', error)
        self.assertIn('429', self.cli(2, self.before, *FLAGS))
        self.assertEqual(len(self.server.requests), count)
        self.assertFalse(self.before.exists())

    def test_matching_pin_cannot_approve_arbitrary_text_or_json(self):
        unsafe = b'{"ok":true,"email":"secret-marker"}'
        pin = hashlib.sha256(unsafe).hexdigest()
        self.server.answers = [(200, unsafe, [fixture.CONSENT])]
        with patch.object(self.service, '_fixture_sha256', pin):
            self.assertIn('502', self.cli(2, self.before, '--exchange', '--fixture-sha256', pin))
        self.enterContext(patch.object(tls, '_EchoHandler', plain._Origin))
        self.server.verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        unsafe = plain.BODY + b'secret-marker\n'
        pin = hashlib.sha256(unsafe).hexdigest()
        self.server.answers = [(200, unsafe, [plain.CONSENT])]
        with patch.dict(os.environ, {plain.SETTING: pin, 'PROXY_WORKBENCH_FETCH_PRESETS':
                                    '{"health":{"language":"en","accept":"text/plain"}}'}):
            self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.home / 'desktop')
        self.assertIn('502', self.cli(2, self.before, '--exchange', '--text-sha256', pin))
        self.assertFalse(self.before.exists())

    def test_tamper_checks_on_desktop_reply_and_private_file(self):
        report, _ = self.cli(0, self.before, *FLAGS)
        digest = report['har_sha256']
        self.review(2, digest, '--fixture-sha256', '0' * 64)
        self.review(2, digest, *fixture.FLAGS, '--port', '1234')
        self.review(2, digest, *fixture.FLAGS, '--confirm-get')
        self.before.chmod(0o644)
        self.review(2, digest, *fixture.FLAGS)
        self.before.chmod(0o600)
        raw = self.before.read_bytes()
        self.before.write_bytes(raw + b' ')
        self.review(2, digest, *fixture.FLAGS)
        for field, changes in [
            ('request', dict(url=self.target)), ('request', dict(bodySize=1)),
            ('response', dict(headers=[dict(name='X-Private', value='secret-marker')])),
            ('_workbenchRoute', dict(tag='secret-marker')), ('_workbenchRoute', dict(protocol='file')),
            ('_workbenchRedaction', dict(excluded=[])), ('_workbenchRedaction', dict(responseHeadersOmitted=False)),
            ('timings', dict(ssl=-1)), ('timings', dict(connect=12345678))]:
            doc = json.loads(raw)
            doc['log']['entries'][0][field].update(changes)
            with patch.object(self.service, 'submit_http', return_value=(doc, None)):
                self.cli(2, self.after, *FLAGS)
            changed = json.dumps(doc).encode()
            self.before.write_bytes(changed)
            self.review(2, hashlib.sha256(changed).hexdigest(), *fixture.FLAGS)
        self.assertFalse(self.after.exists())
        self.assertEqual(len(self.server.requests), 1)
