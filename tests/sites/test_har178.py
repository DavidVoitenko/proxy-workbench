"""Loopback-only signed requests from the desktop to an in-process HTTPS service."""
from contextlib import redirect_stderr, redirect_stdout
import copy
import io
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch, owner_fetch_har, web_bot_auth
from tests.sites import test_owner_har171 as fixture, test_web_bot_https as wire


SETTING = 'PROXY_WORKBENCH_FETCH_PRESETS'
HEALTH = dict(language='en', accept='application/json', marker='probe-a')
PRESETS = dict(health=HEALTH, page=dict(language='uk', accept='text/html'))


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class SignedComparison(unittest.TestCase):
    post = fixture.OwnerHAR.post

    def setUp(self):
        self.enterContext(patch.dict(os.environ, {SETTING: json.dumps(PRESETS)}))
        fixture.OwnerHAR.start(self)
        self.data = self.home / 'desktop'

    def configure(self, raw, url=None):
        with patch.dict(os.environ, {SETTING: raw, 'PROXY_WORKBENCH_FETCH_URL': url or self.target}):
            self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.data)

    def capture(self, preset='health', **changes):
        with httpx.Client(base_url=self.desktop.client.base_url, trust_env=False) as client:
            response = client.post('/api/fetch', headers={'X-Workbench-Fetch-Token': self.capability},
                                   json=dict(self.body, preset=preset, record_har=True, **changes))
        fixture.OwnerHAR.entry(self, response)
        for marker in ('health', 'probe-a', 'application/json', 'X-Workbench-Marker'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def compare(self, before, after, code, domain='owner.invalid'):
        argv = ['har-compare', '--domain', domain]
        for side, doc in (('before', before), ('after', after)):
            path = self.home / (side + '.har')
            path.write_text(json.dumps(doc), encoding='utf-8')
            argv.extend(['--' + side, str(path)])
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            actual = __main__.main(argv)
        self.assertEqual(actual, code, err.getvalue())
        for marker in (self.target, self.capability, 'private', 'probe-a', 'health', str(self.home),
                       before['log'].get(owner_fetch_har.SCOPE_FIELD, 'no-secret')):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        if code == 2:
            self.assertEqual(out.getvalue(), '')
            self.assertTrue(err.getvalue().startswith('error: '))
            return
        self.assertFalse(err.getvalue())
        return json.loads(out.getvalue())

    def test_scoped_post_to_cli_after_restart_and_incomplete_200(self):
        self.server.answers.extend([(200, b'truncated'), (200, b'OK')])
        first = self.capture()
        self.configure(json.dumps(PRESETS, sort_keys=True))
        failed = self.capture()
        last = self.capture()
        self.compare(first, first, 0)
        report = self.compare(first, failed, 1)
        self.assertEqual(report['totals']['new_failures'], 1)
        self.assertEqual(report['after']['transfer_errors'], 1)
        row, = report['changes']
        self.assertIn('result', row['fields'])
        self.assertEqual(row['after']['status'], 200)
        self.assertEqual(row['after']['failure'], 'transfer_error')
        self.assertEqual(row['after']['received_bytes'], 9)
        self.assertEqual(row['after']['body_bytes'], -1)
        self.assertEqual(self.compare(failed, failed, 1)['totals']['unchanged'], 1)
        self.assertEqual(self.compare(failed, last, 1)['totals']['recovered'], 1)
        self.assertIn('body_bytes', self.compare(first, last, 1)['changes'][0]['fields'])
        self.assertEqual((self.data / '.owner-fetch' / 'har-key').stat().st_mode & 0o777, 0o600)
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (3, 3))
        for _, fields in self.server.requests:
            self.assertTrue(verifier.verify('GET', self.target, fields))
            headers = httpx.Headers(fields)
            self.assertEqual(headers['Accept-Language'], 'en')
            self.assertEqual(headers['Accept'], 'application/json')
            self.assertEqual(headers['X-Workbench-Marker'], 'probe-a')
            self.assertEqual(headers['Accept-Encoding'], 'identity')
            self.assertNotIn(self.capability, repr(fields))
        for _, fields in self.server.tunnels:
            self.assertNotIn('probe-a', repr(fields))

    def test_profile_page_and_invalid_recordings_do_not_match(self):
        self.server.answers *= 4
        first = self.capture()
        self.compare(first, self.capture('page'), 2)
        headers = httpx.Headers(self.server.requests[-1][1])
        self.assertEqual(headers['Accept-Language'], 'uk')
        self.assertEqual(headers['Accept'], 'text/html')
        self.assertNotIn('X-Workbench-Marker', headers)
        self.configure(json.dumps(dict(health=dict(HEALTH, marker='probe-b'))))
        self.compare(first, self.capture(), 2)
        other = self.target + '/next'
        self.configure(json.dumps(PRESETS), other)
        self.compare(first, self.capture(url=other), 2)
        self.compare(first, first, 2, 'example.test')
        for change in (lambda log: log.pop(owner_fetch_har.SCOPE_FIELD),
                       lambda log: log.update(_workbenchOwnerScope='private'),
                       lambda log: log['entries'].extend(log['entries']),
                       lambda log: log['entries'][0].update(_result='private'),
                       lambda log: log['entries'][0]['response'].update(_receivedBytes=True)):
            bad = copy.deepcopy(first)
            change(bad['log'])
            self.compare(first, bad, 2)

    def test_no_caller_headers_bad_tables_or_downgrade(self):
        for preset in (None, '', True, [], {}, 'probe\r\nX: private', 'A', 'a' * 25):
            self.assertEqual(self.post(preset=preset).status_code, 400)
        for key in ('headers', 'language', 'accept', 'marker', 'user-agent'):
            self.assertEqual(self.post(preset='health', **{key: 'private'}).status_code, 400)
        self.assertEqual(self.post(preset='health', url=self.target + '/next').status_code, 403)
        self.assertEqual(self.post(preset='unknown').status_code, 403)
        for bad in (dict(marker='a\r\nX: private'), dict(marker=None), dict(accept='*/*'),
                    dict(language='en,fr'), dict(cookie='private'), dict(headers={})):
            self.configure(json.dumps(dict(health=HEALTH, bad=dict(HEALTH, **bad))))
            self.assertEqual(self.post(preset='health').status_code, 403)
        for raw in ('', '[]', ' ' * 4097, '{"health":{}, "health":' + json.dumps(HEALTH) + '}'):
            self.configure(raw)
            self.assertEqual(self.post(preset='health').status_code, 403)
        self.assertFalse(self.server.tunnels)
        self.assertEqual(self.post().status_code, 200)
        self.assertNotIn('X-Workbench-Marker', httpx.Headers(self.server.requests[0][1]))

    def test_unsafe_key_and_refusal_stop_all_presets(self):
        self.server.answers = [(429, b'private')]
        folder = self.data / '.owner-fetch'
        folder.mkdir(mode=0o700, exist_ok=True)
        key = folder / 'har-key'
        key.symlink_to(self.home / 'missing')
        self.assertEqual(self.post(record_har=True, preset='health').json(), {'code': 'har_unavailable'})
        self.assertFalse(self.server.tunnels)
        key.unlink()
        self.assertEqual(self.capture()['log']['entries'][0]['response']['status'], 429)
        self.assertEqual(self.post(preset='page').json(), {'code': 'service_pause'})
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (1, 1))
