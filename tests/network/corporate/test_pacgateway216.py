"""Opt-in PAC-wide Kerberos routing. Only approved direct exceptions may leave the proxy."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac as corporate_pac, pac_kerberos as kerberos


class Gateway(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.file = self.home / 'corp.pac'
        self.set_program('if (host === "direct.team.example" || host === "other.team.example") return "DIRECT";'
                         'return "HTTPS proxy.corp.example:8443";')
        self.serve = ['--serve-kerberos', str(self.home), '--confirm-kerberos-spn', 'HTTP/proxy.corp.example']

    def set_program(self, body):
        self.file.write_text('function FindProxyForURL(url,host){' + body + '}')
        self.common = ['pac-review', '--pac', str(self.file), '--confirm-sha256',
                       hashlib.sha256(self.file.read_bytes()).hexdigest(),
                       '--confirm-owned-host', 'reference.team.example', '--confirm-owned-host', 'direct.team.example',
                       '--confirm-direct-host', 'direct.team.example']
        self.args = [*self.common, '--confirm-pac-gateway', '--proxy-from-pac']

    def launch(self, argv, code=0):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            self.assertEqual(__main__.main(argv), code, out.getvalue())
        self.assertNotIn('proxy.corp.example', out.getvalue())
        self.assertNotIn('team.example', out.getvalue())
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue())

    def test_compare_scopes_and_explicit_exceptions(self):
        def preview(args, host, code):
            result = self.launch([*args, '--url', f'https://{host}/'], code)
            return result['rows'][0]['connect']
        exact = [*self.common, '--approved-proxy', 'https://proxy.corp.example:8443']
        self.assertEqual(preview(exact, 'api.team.example', 1)['route'], 'blocked')
        for args in (self.args, [*exact, '--confirm-pac-gateway']):
            self.assertEqual(preview(args, 'api.team.example', 0)['scope'], 'pac')
            self.assertEqual(preview(args, 'direct.team.example', 0)['route'], 'direct')
            for name in ('proxy.corp.example', 'other.team.example', 'office.local'):
                self.assertEqual(preview(args, name, 1)['route'], 'blocked')

    def test_ssl_pins_before_gss_and_mutual_even_without_extra_switch(self):
        provider = self.enterContext(patch.object(kerberos.sspi, 'load', side_effect=OSError()))
        self.assertEqual(self.launch(self.args + self.serve[:-1] + ['HTTP/another.example'], 1)['code'],
                         'kerberos_proxy_mismatch')
        provider.assert_not_called()
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            __main__.main(self.args + self.serve + ['--approved-proxy', 'https://proxy.corp.example:8443'])
        args = corporate_pac._parser().parse_args(self.args[1:] + self.serve + ['--seconds', '60'])
        guard = kerberos.KerberosGrant(args, 'https://proxy.corp.example:8443')
        self.assertTrue(guard.require_mutual)
        self.assertTrue(guard.allows_name('api.team.example'))
        for name in ('other.team.example', '192.0.2.1', 'proxy.corp.example', '127.0.0.1', 'office.local'):
            self.assertFalse(guard.allows_name(name))
        self.file.write_text('changed')
        self.assertEqual(self.launch(self.args + self.serve, 1)['code'], 'pac_pin_mismatch')
        provider.assert_not_called()

    def test_unapproved_or_ambiguous_proxy_never_reaches_authentication(self):
        with patch.object(kerberos.sspi, 'load') as provider:
            for body, error in [
                ('return "DIRECT";', 'kerberos_proxy_mismatch'),
                ('return "PROXY proxy.corp.example:8080";', 'kerberos_proxy_mismatch'),
                ('if (host === "api.team.example") return "HTTPS alternate.example:443";'
                 'return "HTTPS proxy.corp.example:8443";', 'proxy_not_approved'),
                ('if (url === "x") return "DIRECT"; return "HTTPS proxy.corp.example:8443";',
                 'pac_url_condition_forbidden'),
            ]:
                self.set_program(body)
                self.assertEqual(self.launch(self.args + self.serve, 1)['code'], error)
            provider.assert_not_called()
