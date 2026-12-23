"""One local CLI POST per explicit request through the real loopback Desktop fixture."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch_har, web_bot_auth
from tests.sites import test_har178 as presets, test_owner_har171 as fixture, test_web_bot_https as wire


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class OwnerHarClient(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {presets.SETTING: json.dumps(presets.PRESETS)}))
        fixture.OwnerHAR.start(self)
        self.header = self.home / 'fetch.header'
        self.header.write_text('X-Workbench-Fetch-Token: ' + self.capability + '\n', encoding='ascii')
        self.header.chmod(0o600)
        self.before = self.home / 'before.har'
        self.after = self.home / 'after.har'
        self.args = ['owner-har', '--port', str(self.desktop.server.server_port),
                     '--header-file', str(self.header), '--preset', 'health', '--country', 'DE', '--confirm-get']

    def cli(self, expected, output, *options, args=None):
        argv = (args or self.args) + ['--output', str(output), *options]
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = __main__.main(argv)
        self.assertEqual(status, expected, err.getvalue())
        for secret in (self.target, self.capability, str(self.home), self.body['group'],
                       'probe-a', 'health', 'private-body-171', 'secret-marker'):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        if expected == 2:
            self.assertEqual(out.getvalue(), '')
            self.assertIn('error: ', err.getvalue())
            return err.getvalue()
        return json.loads(out.getvalue()), err.getvalue()

    def test_signed_get_and_comparison_match_offline_cli(self):
        self.server.answers.append((200, b'truncated'))
        first, err = self.cli(0, self.before)
        self.assertEqual((first['status'], first['result'], err), (200, 'success', ''))
        self.assertEqual(self.before.stat().st_mode & 0o777, 0o600)
        report, err = self.cli(1, self.after, '--before', str(self.before))
        self.assertEqual(err, '')
        self.assertEqual(report['totals']['new_failures'], 1)
        self.assertEqual(report['changes'][0]['after']['failure'], 'transfer_error')
        for path in (self.before, self.after):
            raw = path.read_text()
            for secret in (self.target, self.capability, self.body['group'], 'probe-a', 'health',
                           'secret-cookie', 'private-body-171', '192.0.2.77', str(self.home)):
                self.assertNotIn(secret, raw)
            self.assertNotIn(json.loads(raw)['log'][owner_fetch_har.SCOPE_FIELD], json.dumps(report))
        argv = ['har-compare', '--domain', 'owner.invalid', '--before', str(self.before), '--after', str(self.after)]
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(__main__.main(argv), 1)
        self.assertEqual(report, json.loads(out.getvalue()))
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (2, 2))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        for _, fields in self.server.requests:
            self.assertTrue(verifier.verify('GET', self.target, list(fields.items())))
            self.assertEqual(httpx.Headers(fields)['X-Workbench-Marker'], 'probe-a')
            self.assertNotIn(self.capability, repr(fields))

    def test_pause_no_repeats_and_no_downgrade(self):
        self.assertIn('403', self.cli(2, self.before, args=['unknown' if a == 'health' else a for a in self.args]))
        self.server.answers = [(429, b'private-body-171')]
        report, err = self.cli(1, self.before)
        self.assertEqual(report['status'], 429)
        self.assertIn('Retry-After:', err)
        err = self.cli(2, self.after)
        self.assertIn('429', err)
        self.assertIn('Retry-After:', err)
        self.assertFalse(self.after.exists())
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (1, 1))

    def test_no_contact_for_unsafe_files_or_missing_consent(self):
        self.cli(2, self.after, args=self.args[:-1])
        self.cli(2, self.after, '--retries', '1')
        self.cli(2, self.after, '--token', self.capability)
        self.cli(2, self.after, '--before', str(self.header))
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL=self.target + '?secret-marker'):
            self.cli(2, self.after)
        self.before.write_text('keep')
        self.cli(2, self.before)
        self.assertEqual(self.before.read_text(), 'keep')
        link = self.home / 'link.har'
        link.symlink_to(self.after)
        self.cli(2, link)
        self.header.chmod(0o644)
        self.cli(2, self.after)
        self.header.chmod(0o600)
        with self.header.open('a') as stream:
            stream.write('Cookie: secret-marker\n')
        self.cli(2, self.after)
        self.assertFalse(self.after.exists())
        self.assertFalse(self.server.tunnels)

    def test_scope_mismatch_and_untrusted_desktop_fields(self):
        self.server.answers *= 2
        self.cli(0, self.before)
        err = self.cli(2, self.after, '--before', str(self.before),
                       args=['page' if a == 'health' else a for a in self.args])
        self.assertIn('incompatible', err)
        doc = json.loads(self.before.read_text())
        doc['log']['entries'][0]['response']['content']['text'] = 'secret-marker'
        for data in (json.dumps(doc).encode(), b'{"log":1,"log":2}', b'[]', b'x' * 4097):
            with patch.object(self.desktop.app.owner_fetch, 'submit_http', return_value=(data, None)):
                self.cli(2, self.after)
        self.assertFalse(self.after.exists())
        self.assertEqual(len(self.server.requests), 2)
