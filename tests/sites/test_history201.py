"""One signed, consented test response through a live loopback group and the owner-har CLI."""
import hashlib
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch, owner_fetch_har, web_bot_auth
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites import test_owner_fetch_integrated as integrated
from tests.sites import test_owner_har183 as client, test_web_bot_https as wire


SETTING = 'PROXY_WORKBENCH_FETCH_HAR_FIXTURE_SHA256'
BODY = b'{"ok":true,"database":true,"cache":false}\n'
DIGEST = hashlib.sha256(BODY).hexdigest()
FLAGS = ['--fixture-sha256', DIGEST]
CONSENT = ('X-Workbench-HAR', 'fixture-v1')


class _Origin(tls._QuietHandler):
    def do_GET(self):
        with self.server.lock:
            self.server.requests.append((self.path, dict(self.headers)))
            status, body, headers = self.server.answers.pop(0)
        self.send_response(status, 'private-reason')
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body) + int(body == b'truncated')))
        self.send_header('Connection', 'close')
        self.send_header('Cache-Control', 'no-store')
        for field in headers:
            self.send_header(*field)
        self.end_headers()
        self.wfile.write(body)


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class TestVerifiedHistory(unittest.TestCase):
    cli = client.OwnerHarClient.cli
    post = integrated.LiveGroupFetch.post

    def setUp(self):
        self.enterContext(patch.dict(os.environ, {SETTING: DIGEST}))
        client.OwnerHarClient.setUp(self)
        self.enterContext(patch.object(tls, '_EchoHandler', _Origin))
        self.server.answers = [(200, BODY, [CONSENT])]

    def configure(self, digest):
        with patch.dict(os.environ, {SETTING: digest}):
            self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.home / 'desktop')

    def test_signed_get_and_private_recording_default_stays_redacted(self):
        self.server.answers *= 2
        report, err = self.cli(0, self.before, *FLAGS)
        self.assertEqual((report['status'], report['received_bytes'], err), (200, len(BODY), ''))
        self.assertEqual(self.before.stat().st_mode & 0o777, 0o600)
        self.assertLessEqual(self.before.stat().st_size, owner_fetch_har.MAX_HAR_BYTES)
        path, headers = self.server.requests[0]
        self.assertEqual(path, '/ready')
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.assertTrue(verifier.verify('GET', self.target, list(headers.items())))
        sent = httpx.Headers(headers)
        raw = self.before.read_text()
        log = json.loads(raw)['log']
        entry, = log['entries']
        self.assertEqual(entry['request']['url'], owner_fetch_har.PLACEHOLDER)
        self.assertEqual(entry['request']['headers'], [
            {'name': k, 'value': sent[k]} for k in ('Accept', 'Accept-Language', 'Accept-Encoding')])
        self.assertEqual(entry['response']['headers'], [
            {'name': 'Content-Type', 'value': 'application/json'},
            {'name': 'Content-Length', 'value': str(len(BODY))},
            {'name': CONSENT[0], 'value': CONSENT[1]}])
        self.assertEqual(entry['response']['content'],
                         dict(text=BODY.decode(), size=len(BODY), mimeType='application/json'))
        for secret in (self.target, self.capability, self.body['group'], self.directory['keys'][0]['kid'],
                       'private-reason', 'probe-a', DIGEST, *(sent[k] for k in wire.SIGNATURE_HEADERS)):
            self.assertNotIn(secret, raw + repr(report))
        self.cli(2, self.after, '--repeat', str(self.before))
        self.cli(0, self.after)
        redacted = json.loads(self.after.read_text())['log']
        self.assertNotEqual(redacted[owner_fetch_har.SCOPE_FIELD], log[owner_fetch_har.SCOPE_FIELD])
        row, = redacted['entries']
        for side in ('request', 'response'):
            self.assertEqual(row[side]['headers'], [])
        self.assertNotIn('text', row['response']['content'])
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (2, 2))

    def test_no_contact_for_missing_permissions_or_mixed_modes(self):
        for flags in (['--timeline'], ['--before', 'other'], ['--repeat', 'other'],
                      ['--compare-group', '1' * 16], FLAGS):
            self.cli(2, self.before, *FLAGS, *flags)
        options = dict(record_har=True, preset='health', fixture_sha256=DIGEST)
        for change in (dict(record_har=False), dict(fixture_sha256=None), dict(fixture_sha256='0' * 63),
                       dict(retries=1), dict(include_exit_ip=True), dict(repeat_scope='0' * 64)):
            self.assertEqual(self.post(**{**options, **change}).status_code, 400)
        for change in (dict(preset='page'), dict(url=self.target + '/other'), dict(fixture_sha256='0' * 64)):
            self.assertEqual(self.post(**{**options, **change}).status_code, 403)
        self.configure('')
        self.assertIn('403', self.cli(2, self.before, *FLAGS))
        self.assertFalse(self.server.tunnels)
        self.assertFalse(self.before.exists())

    def test_scope_and_exact_digest_cannot_authorize_sensitive_content(self):
        for unsafe in (b'{"ok":true,"password":"secret-marker"}', b'{"ok":"secret-marker"}',
                       b'{"ok":true,"ok":false}', b'{"ok":1}', b'{"ok":true,"user":true}',
                       b'{"ok":true}' + b' ' * 128):
            digest = hashlib.sha256(unsafe).hexdigest()
            self.configure(digest)
            self.server.answers = [(200, unsafe, [CONSENT])]
            reply = self.post(preset='health', record_har=True, fixture_sha256=digest)
            self.assertEqual(reply.status_code, 502)
            self.assertEqual(reply.json(), {'code': 'too_large' if len(unsafe) > 128 else 'fetch_failed'})

    def test_site_consent_framing_and_pause(self):
        self.server.answers = [
            (200, BODY, []), (200, BODY, [CONSENT, CONSENT]),
            (200, BODY, [CONSENT, ('Set-Cookie', 'secret-marker=1')]),
            (200, BODY, [CONSENT, ('Content-Type', 'text/html')]),
            (200, BODY, [CONSENT, ('Cache-Control', 'public')]),
            (200, BODY.rstrip(), [CONSENT]), (200, b'truncated', [CONSENT]),
            (302, BODY, [CONSENT]), (429, BODY, [('Retry-After', '120')]),
        ]
        count = len(self.server.answers)
        for _ in range(count):
            err = self.cli(2, self.before, *FLAGS)
            self.assertIn('502', err)
            self.assertFalse(self.before.exists())
        self.assertIn('Retry-After:', err)
        self.assertIn('429', self.cli(2, self.before))
        self.assertEqual(len(self.server.requests), count)

    def test_local_client_rechecks_every_field_and_hash(self):
        self.cli(0, self.before, *FLAGS)
        for mutation in ('extra', 'hash', 'size', 'value'):
            doc = json.loads(self.before.read_text())
            item = doc['log']['entries'][0]
            if mutation == 'extra':
                item['response']['headers'].append(dict(name='Authorization', value='secret-marker'))
            elif mutation == 'hash':
                item['response']['content']['text'] = '{"ok":true,"database":false,"cache":true}\n'
            elif mutation == 'size':
                item['response']['content']['size'] += 1
            else:
                item['request']['headers'][1]['value'] = 'secret-marker'
            with patch.object(self.desktop.app.owner_fetch, 'submit_http', return_value=(doc, None)):
                self.cli(2, self.after, *FLAGS)
            self.assertFalse(self.after.exists())
