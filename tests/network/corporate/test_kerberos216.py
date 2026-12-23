"""CLI consent, private MIT cache selection and GSSAPI context invariants, offline."""
from contextlib import redirect_stderr, redirect_stdout
import ctypes as c
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac_gssapi as gss, pac_kerberos as port


class KerberosCLI(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.file = self.data / 'proxy.pac'
        self.file.write_bytes(b'function FindProxyForURL(url,host){return "HTTPS proxy.corp.example:8443";}')
        self.args = ['pac-review', '--pac', str(self.file), '--confirm-sha256',
                     hashlib.sha256(self.file.read_bytes()).hexdigest(),
                     '--approved-proxy', 'https://proxy.corp.example:8443',
                     '--confirm-owned-host', 'service.team.example', '--kerberos-gssapi']
        self.serve = ['--serve-kerberos', str(self.data), '--confirm-kerberos-spn', 'HTTP/proxy.corp.example']
        self.provider = self.enterContext(patch.object(gss, 'load'))
        self.sspi = self.enterContext(patch.object(port.sspi, 'load'))
        self.addCleanup(self.sspi.assert_not_called)
        self.enterContext(patch.dict(os.environ, KRB5CCNAME='', KRB5_TRACE=''))

    def refused(self, code, serve):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(__main__.main(self.args + serve), 1)
        self.assertEqual(json.loads(out.getvalue())['code'], code)
        self.assertEqual(err.getvalue(), '')
        for field in (str(self.data), 'private-message', 'local_key', 'proxy.corp.example'):
            self.assertNotIn(field, out.getvalue())

    def test_explicit_consent_before_provider(self):
        for target in (['--url', 'https://service.team.example/'], self.serve[:2]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                __main__.main(self.args + target)
        self.refused('kerberos_proxy_mismatch', self.serve[:-1] + ['HTTP/another.corp.example'])
        self.file.write_bytes(b'changed')
        self.refused('pac_pin_mismatch', self.serve)
        self.provider.assert_not_called()

    def test_no_default_provider_or_cache(self):
        self.provider.side_effect = OSError('private-message')
        self.refused('mit_gssapi_required', self.serve)
        self.provider.side_effect = None
        for name in ('', 'DIR:/other', 'FILE:relative', 'FILE://' + str(self.file),
                     'FILE:' + str(self.data), 'FILE:' + str(self.data / 'missing')):
            os.environ['KRB5CCNAME'] = name
            self.refused('kerberos_cache_required', self.serve)

    @unittest.skipIf(os.name == 'nt', 'POSIX cache permissions')
    def test_private_regular_cache_without_tracing(self):
        self.file.chmod(0o600)
        os.environ['KRB5CCNAME'] = 'FILE:' + str(self.file)
        self.assertEqual(gss.cache_name(), os.fsencode(os.environ['KRB5CCNAME']))
        os.environ['KRB5_TRACE'] = '/dev/stderr'
        self.refused('kerberos_cache_required', self.serve)
        os.environ['KRB5_TRACE'] = ''
        self.file.chmod(0o644)
        self.refused('kerberos_cache_required', self.serve)
        self.file.chmod(0o600)
        link = self.data / 'link'
        link.symlink_to(self.file)
        os.environ['KRB5CCNAME'] = 'FILE:' + str(link)
        self.refused('kerberos_cache_required', self.serve)


class ContextChecks(unittest.TestCase):
    def test_only_mutual_without_delegation_and_always_release(self):
        for flags, status in ((2, 0), (0, 0), (3, 0), (2, 2)):
            with self.subTest(flags=flags, status=status):
                lib = Mock()
                ctx = gss.KerberosContext(lib, 'HTTP/proxy.corp.example', mutual=True)
                ctx.context.value = 1  # Pending context awaiting the server proof.
                ctx.credentials.value = 2
                ctx.target.value = 3

                def finish(*args):
                    self.assertIs(args[4], lib.kerberos)
                    self.assertEqual(args[5], 2)
                    c.cast(args[11], c.POINTER(c.c_uint32))[0] = flags
                    return status

                lib.gss_init_sec_context.side_effect = finish
                if flags == 2 and status == 0:
                    self.assertEqual(ctx.step(b'proof'), b'')
                    self.assertTrue(ctx.complete)
                else:
                    with self.assertRaises(OSError):
                        ctx.step(b'proof')
                    self.assertFalse(ctx.complete)
                ctx.close()
                ctx.close()
                with self.assertRaises(OSError):
                    ctx.step(b'proof')
                lib.gss_release_buffer.assert_called_once()
                lib.gss_delete_sec_context.assert_called_once()
                lib.gss_release_cred.assert_called_once()
                lib.gss_release_name.assert_called_once()

    def test_missing_explicit_credential_never_uses_default(self):
        lib = Mock(cache=b'FILE:/private', kerberos=c.c_void_p(1))
        ctx = gss.KerberosContext(lib, 'HTTP/proxy.corp.example', mutual=True)

        def imported(*args):
            c.cast(args[3], c.POINTER(c.c_void_p))[0] = 3
            return 0

        lib.gss_import_name.side_effect = imported
        lib.gss_acquire_cred_from.return_value = 0  # No actual handle returned.
        with patch.object(gss, 'cache_name', return_value=lib.cache), self.assertRaises(OSError):
            ctx.step(None)
        ctx.close()
        lib.gss_acquire_cred_from.assert_called_once()
        lib.gss_init_sec_context.assert_not_called()
        lib.gss_release_name.assert_called_once()
