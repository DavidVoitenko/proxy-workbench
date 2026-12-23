"""One fixed loopback proxy. No application, container or watched page starts."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.monitor import pages as monitor
from proxy_workbench.proxies.own import gateway as personal_gateway
from proxy_workbench.base import project_sign


class Response(io.BytesIO):
    status = 200


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.home / 'proxies.json'
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_GATEWAY_TOKEN='PRIVATE',
                                     HTTP_PROXY='http://PRIVATE:PRIVATE@127.0.0.1:8080'))
        endpoint = SimpleNamespace(canonical='http://fixture.invalid:8123')
        self.status = personal_gateway._PrivatePool(self.home, endpoint).snapshot(0)
        self.connection = self.enterContext(patch.object(monitor, 'HTTPConnection'))
        self.reply(self.status)

    def reply(self, body, code=200):
        response = Response(body if isinstance(body, bytes) else json.dumps(body).encode())
        response.status = code
        self.connection.return_value.getresponse.return_value = response

    def cli(self, *args, expected=0):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            result = monitor.main(['--personal-port', '48001', '--confirm-personal', *args])
        self.assertEqual(result, expected)
        for hidden in ('PRIVATE', str(self.home), 'fixture.invalid'):
            self.assertNotIn(hidden, stream.getvalue())
        return json.loads(stream.getvalue())

    def test_exact_personal_shape_and_no_credential_transport(self):
        result = self.cli('--output', str(self.target), '--reuse-seconds', '900')
        self.assertTrue(result['written'])
        self.assertFalse(result['identity_verified'])
        self.assertEqual(json.loads(self.target.read_bytes()), {
            'workbench-personal': {'label': 'Workbench personal', 'url': 'http://127.0.0.1:48001',
                                   'reuse_time_minimum': 900}})
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        self.connection.assert_called_once_with('127.0.0.1', 48001, timeout=2)
        self.connection.return_value.request.assert_called_once_with('GET', '/status',
                                                                     headers={'Connection': 'close'})
        self.connection.return_value.close.assert_called_once()

    def test_check_only_and_refuse_public_empty_or_ambiguous_status(self):
        self.assertFalse(self.cli()['written'])
        for changes in (dict(available=False), dict(available=0), dict(proxies=2), dict(available=True),
                        dict(generation='PRIVATE'), dict(binding={'pool_id': 'PRIVATE'}),
                        dict(top=[{'proxy': 'PRIVATE'}]), dict(quarantine_state='current')):
            with self.subTest(changes=changes):
                self.reply({**self.status, **changes})
                self.cli('--output', str(self.target), expected=1)
        for raw, code in ((b'PRIVATE', 407), (b'PRIVATE', 302), (b'PRIVATE', 200),
                          (b'x' * 17000, 200), (b'{"available":1,"available":0}', 200)):
            self.reply(raw, code)
            self.cli('--output', str(self.target), expected=1)
        self.assertFalse(self.target.exists())

    def test_no_consent_or_arbitrary_destination(self):
        for port in (True, 1, 65536, 'PRIVATE@localhost:48001'):
            with self.assertRaises(monitor.MonitorError):
                monitor.prepare(port, confirmed=True)
        for consent in (1, 'true', False):
            with self.assertRaises(monitor.MonitorError):
                monitor.prepare(48001, confirmed=consent)
        for seconds in (True, 0, 59, 86401):
            with self.assertRaises(monitor.MonitorError):
                monitor.prepare(48001, confirmed=True, reuse_seconds=seconds)
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit):
            monitor.main(['--personal-port', 'http://PRIVATE@localhost:80'])
        self.assertNotIn('PRIVATE', err.getvalue())
        self.connection.assert_not_called()

    def test_never_overwrite_an_existing_or_racing_file(self):
        def race():
            self.target.write_bytes(b'PRIVATE')
            return Response(json.dumps(self.status).encode())

        self.connection.return_value.getresponse.side_effect = race
        self.cli('--output', str(self.target), expected=1)
        self.assertEqual(self.target.read_bytes(), b'PRIVATE')
        self.cli('--output', str(self.target), expected=1)
        self.assertEqual(self.connection.call_count, 1)
        self.assertFalse(list(self.home.glob('.pwb-write-*')))

    @unittest.skipUnless(os.name == 'posix', 'POSIX paths')
    def test_symlink_and_wrong_filename_are_rejected(self):
        link = self.home / 'linked'
        link.symlink_to(self.home, target_is_directory=True)
        for dest in (link / 'proxies.json', self.home / 'other.json'):
            self.cli('--output', str(dest), expected=1)
        self.connection.assert_not_called()

    def test_compose_uses_host_loopback_empty_defaults_and_paused_start(self):
        text = (Path(__file__).resolve().parents[3] / 'integrations/changedetection/compose.yaml').read_text()
        for value in ('network_mode: host', 'pull_policy: never', 'include_default_watches=False',
                      'LISTEN_HOST: "127.0.0.1"', 'target: /datastore/proxies.json',
                      'DISABLE_VERSION_CHECK: "true"', '- -P\n      - "true"'):
            self.assertIn(value, text)
        settings = text.replace(f'# {project_sign.LINE}\n', '', 1)     # The only address is in a comment.
        for value in ('0.0.0.0', 'ports:', 'http://', 'https://', 'ALLOW_IANA_RESTRICTED_ADDRESSES'):
            self.assertNotIn(value, settings)
