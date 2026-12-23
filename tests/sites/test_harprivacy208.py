"""Private JSON changes across separately pinned GETs via the loopback TLS fixture."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch_har as har, web_bot_auth
from tests.sites import test_history201 as fixture, test_web_bot_https as wire


SECOND = b'{"ok":true,"database":false,"queue":true}\n'
PIN = hashlib.sha256(SECOND).hexdigest()


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class TestFixtureChanges(unittest.TestCase):
    cli = fixture.TestVerifiedHistory.cli
    configure = fixture.TestVerifiedHistory.configure

    def setUp(self):
        fixture.TestVerifiedHistory.setUp(self)
        self.cli(0, self.before, *fixture.FLAGS)
        self.first = ['--fixture-before', str(self.before), fixture.DIGEST]
        self.second = ['--fixture-after', str(self.after), PIN]

    def offline(self, status, *options):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(['owner-har', *options])
        self.assertEqual(code, status, err.getvalue())
        for secret in (self.target, self.capability, str(self.home), self.body['group'],
                       'secret-marker', 'probe-a', fixture.DIGEST, PIN):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        if status == 2:
            self.assertEqual(out.getvalue(), '')
            self.assertIn('error: ', err.getvalue())
            return
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue())

    def test_two_signed_gets_then_offline_review_equal_length_bodies(self):
        self.assertEqual(len(fixture.BODY), len(SECOND))
        self.configure(PIN)
        self.server.answers = [(200, SECOND, [fixture.CONSENT])]
        report, err = self.cli(1, self.after, *self.first, '--fixture-sha256', PIN)
        self.assertEqual(err, '')
        self.assertEqual(report, dict(schema=1, kind='owner_fixture_compare', review_required=True,
                                     bytes_changed=True, changes=[
                                         dict(field='cache', before=False, after=None),
                                         dict(field='database', before=True, after=False),
                                         dict(field='queue', before=None, after=True)]))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        logs = []
        for path, (url, headers) in zip((self.before, self.after), self.server.requests):
            self.assertEqual(url, '/ready')
            self.assertTrue(verifier.verify('GET', self.target, list(headers.items())))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            raw = path.read_text()
            logs.append(json.loads(raw)['log'])
            for secret in (self.target, self.body['group'], self.capability, 'probe-a', PIN, fixture.DIGEST,
                           *(v for k, v in headers.items() if k.lower() in wire.SIGNATURE_HEADERS)):
                self.assertNotIn(secret, raw)
        self.assertEqual(logs[0][har.FIXTURE_SCOPE_FIELD], logs[1][har.FIXTURE_SCOPE_FIELD])
        self.assertNotEqual(logs[0][har.SCOPE_FIELD], logs[1][har.SCOPE_FIELD])
        with patch.dict(os.environ, {}, clear=True), patch('proxy_workbench.sites.owner_fetch_cli._post') as post:
            self.assertEqual(self.offline(1, *self.first, *self.second), report)
            post.assert_not_called()
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (2, 2))

    def test_order_and_newline_are_not_field_changes(self):
        for index, body in enumerate((b'{"cache":false,"ok":true,"database":true}', fixture.BODY)):
            digest = hashlib.sha256(body).hexdigest()
            self.configure(digest)
            self.server.answers = [(200, body, [fixture.CONSENT])]
            dest = self.home / f'check-{index}.har'
            report, _ = self.cli(0, dest, *self.first, '--fixture-sha256', digest)
            self.assertEqual(report['changes'], [])
            self.assertFalse(report['review_required'])
            self.assertEqual(report['bytes_changed'], body != fixture.BODY)
            self.assertEqual(self.offline(0, *self.first, '--fixture-after', str(dest), digest), report)

    def test_untrusted_files_and_mixed_modes_never_send_a_second_get(self):
        self.cli(2, self.after, *self.first)
        self.cli(2, self.after, *self.first, *fixture.FLAGS, args=self.args[:-1])
        self.cli(2, self.after, *self.first, *self.second, *fixture.FLAGS)
        self.cli(2, self.after, *self.first, *self.first, *fixture.FLAGS)
        self.cli(2, self.after, *self.first[:-1], PIN, *fixture.FLAGS)
        self.offline(2, *self.first, '--fixture-after', str(self.before), fixture.DIGEST)
        self.offline(2, *self.first, *self.second, '--confirm-get')
        self.before.chmod(0o644)
        self.cli(2, self.after, *self.first, *fixture.FLAGS)
        self.before.chmod(0o600)
        original = self.before.read_text()
        for change in ('old', 'scope', 'headers', 'cookies', 'body'):
            doc = json.loads(original)
            log = doc['log']
            item = log['entries'][0]
            pin = fixture.DIGEST
            if change == 'old':
                del log[har.FIXTURE_SCOPE_FIELD]
            elif change == 'scope':
                log[har.FIXTURE_SCOPE_FIELD] = 'secret-marker'
            elif change == 'headers':
                item['request']['headers'].append(dict(name='Authorization', value='secret-marker'))
            elif change == 'cookies':
                item['response']['cookies'].append(dict(name='cookie', value='secret-marker'))
            else:
                text = '{"ok":true,"password":"secret-marker"}'
                item['response']['content']['text'] = text
                pin = hashlib.sha256(text.encode()).hexdigest()
            self.before.write_text(json.dumps(doc))
            self.cli(2, self.after, *self.first[:-1], pin, *fixture.FLAGS)
        self.assertFalse(self.after.exists())
        self.assertEqual(len(self.server.requests), 1)

    def test_another_page_or_cookie_produces_no_report(self):
        self.server.answers = [(200, SECOND, [fixture.CONSENT, ('Set-Cookie', 'secret-marker')]),
                               (200, SECOND, [fixture.CONSENT]), (200, SECOND, [fixture.CONSENT])]
        self.configure(PIN)
        self.assertIn('502', self.cli(2, self.after, *self.first, '--fixture-sha256', PIN))
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL=self.target + '/other'):
            self.configure(PIN)
            self.assertIn('matching', self.cli(2, self.after, *self.first, '--fixture-sha256', PIN))
            self.assertFalse(self.after.exists())
            self.cli(0, self.after, '--fixture-sha256', PIN)
        self.offline(2, *self.first, *self.second)
        self.assertEqual(len(self.server.requests), 4)
