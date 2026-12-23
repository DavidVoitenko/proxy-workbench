"""Owner signatures and replay policy using ephemeral keys and local fixtures only."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from proxy_workbench.sites import web_bot_auth as auth, web_bot_keys as keys
from tests.support.offline_guard import offline_network

ORIGIN = 'https://service.test:8443'
AGENT = 'https://agent.test' + auth.DIRECTORY_PATH
TARGET = ORIGIN + '/ready/a%2Fb?x=1&x=2'
SCOPE = dict(agent=AGENT, origin=ORIGIN)


class BotSignatures(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.now = 1800000000
        self.key = Ed25519PrivateKey.generate()
        self.doc = keys.directory(self.key)
        self.scope = dict(SCOPE, clock=lambda: self.now)
        self.signer = auth.Signer(self.key, **self.scope)
        self.verifier = auth.Verifier(self.doc, **self.scope)

    def test_published_public_thumbprint_vector(self):
        # RFC 8037, Appendix A.3. Public input only.
        x = '11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo'
        public = Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(x + '='))
        self.assertEqual(keys.thumbprint(public), 'kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k')

    def test_bind_method_query_and_agent_and_reject_replay(self):
        fields = self.signer.headers('HEAD', TARGET)
        for method, url, code in [('GET', TARGET, 'invalid_signature'),
                                  ('HEAD', TARGET.replace('%2F','%2f'), 'invalid_signature'),
                                  ('HEAD', TARGET + '&y=3', 'invalid_signature'),
                                  ('HEAD', 'https://other.test/', 'origin_mismatch')]:
            with self.assertRaisesRegex(auth.AuthError, code):
                self.verifier.verify(method, url, fields)
        alias = dict(self.scope, agent='https://other-agent.test' + auth.DIRECTORY_PATH)
        with self.assertRaisesRegex(auth.AuthError, 'agent_mismatch'):
            auth.Verifier(self.doc, **alias).verify('HEAD', TARGET, fields)
        with self.assertRaisesRegex(auth.AuthError, 'invalid_signature'):
            auth.Verifier(self.doc, **alias).verify('HEAD', TARGET, {
                **fields, 'Signature-Agent': 'pwb="' + alias['agent'] + '"'})
        key = self.verifier.verify('HEAD', TARGET, {k.lower(): v for k,v in fields.items()})
        self.assertEqual(key, self.doc['keys'][0]['kid'])
        with self.assertRaisesRegex(auth.AuthError, 'replayed_signature'):
            self.verifier.verify('HEAD', TARGET, fields)
        self.assertEqual(self.verifier.verify('HEAD', TARGET, self.signer.headers('HEAD', TARGET)), key)

    def test_reject_ambiguous_and_credential_bearing_inputs(self):
        fields = self.signer.headers('GET', TARGET)
        for item in ({'signature':'pwb=:AAAA:'}, {'host':'other.test'}, {'Host':'service.test'},
                     {'Content-Length':'2'}, {'Authorization':'PRIVATE'}, {'Transfer-Encoding':'chunked'},
                     {'Cookie':'PRIVATE'}, {'Signature-Input':fields['Signature-Input'].replace('pwb=', 'old=')},
                     {'Signature-Agent': '"' + AGENT + '"'},
                     {'Signature': fields['Signature'] + ', pwb=:AAAA:'}):
            with self.assertRaises(auth.AuthError) as caught:
                self.verifier.verify('GET', TARGET, {**fields, **item})
            self.assertNotIn('PRIVATE', str(caught.exception))
        with self.assertRaises(auth.AuthError):
            self.verifier.verify('GET', TARGET, fields, body=b'not empty')
        for wrong in ('http://service.test:8443/check', 'https://name:PRIVATE@service.test:8443/check',
                      ORIGIN + '//host', TARGET + '#fragment', TARGET + '%', TARGET + '\r\n', ORIGIN + '/test path'):
            with self.assertRaises(auth.AuthError):
                self.signer.headers('GET', wrong)
        with self.assertRaises(auth.AuthError):
            self.signer.headers('POST', TARGET)
        with self.assertRaises(auth.AuthError):
            auth.Signer(self.key, **dict(self.scope, agent=AGENT+'?private'))
        with self.assertRaises(auth.AuthError):
            auth.Verifier({'keys':[dict(self.doc['keys'][0], d='PRIVATE')]}, **self.scope)

    def test_key_rotation_and_invalid_requests_never_exhaust_the_window(self):
        old = self.signer.headers('GET', TARGET)
        other = Ed25519PrivateKey.generate()
        fresh = auth.Signer(other, **self.scope).headers('GET', TARGET)
        merged = {'keys': self.doc['keys'] + keys.directory(other)['keys']}
        verifier = auth.Verifier(merged, **self.scope, capacity=2)
        with self.assertRaisesRegex(auth.AuthError, 'unknown_key'):
            self.verifier.verify('GET', TARGET, fresh)
        for _ in range(3):
            with self.assertRaises(auth.AuthError):
                verifier.verify('HEAD', TARGET, old)
        self.assertNotEqual(verifier.verify('GET', TARGET, old), verifier.verify('GET', TARGET, fresh))
        with self.assertRaisesRegex(auth.AuthError, 'replay_window_full'):
            verifier.verify('GET', TARGET, self.signer.headers('GET', TARGET))
        self.now += auth.LIFETIME
        with self.assertRaisesRegex(auth.AuthError, 'outside_signature_window'):
            verifier.verify('GET', TARGET, old)
        verifier.verify('GET', TARGET, self.signer.headers('GET', TARGET))
        self.now -= auth.LIFETIME
        with self.assertRaisesRegex(auth.AuthError, 'clock_rollback'):
            verifier.verify('GET', TARGET, old)

    def test_concurrent_verification_uses_one_nonce_once(self):
        fields = self.signer.headers('GET', TARGET)
        self.now -= 1
        with self.assertRaisesRegex(auth.AuthError, 'outside_signature_window'):
            self.verifier.verify('GET', TARGET, fields)
        self.now += 1

        def verify(_):
            try:
                self.verifier.verify('GET', TARGET, fields)
                return True
            except auth.AuthError as exc:
                self.assertEqual(exc.code, 'replayed_signature')
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(verify, range(16))), 1)

    @unittest.skipUnless(os.name == 'posix','private key storage requires POSIX permissions')
    def test_command_roundtrip_and_private_errors(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        path = str(home / 'PRIVATE-file.pem')
        pub = home / 'keys.json'
        flags = ['--agent',AGENT,'--origin',ORIGIN,'--url',TARGET]
        def call(*args, raw='', code=0):
            proc = subprocess.run([sys.executable,'-B','-m','proxy_workbench','web-bot-auth', *args],
                                  text=True, capture_output=True, input=raw, timeout=10)
            self.assertEqual(proc.returncode, code, proc.stderr)
            for marker in ('PRIVATE', str(home), TARGET):
                self.assertNotIn(marker, proc.stderr + proc.stdout)
            self.assertFalse(proc.stdout if code else proc.stderr)
            return json.loads(proc.stderr if code else proc.stdout)
        directory = call('init','--key',path)
        self.assertEqual(directory,call('public','--key',path))
        self.assertNotIn('d', directory['keys'][0])
        pub.write_text(json.dumps(directory))
        signed = call('sign','--key',path,*flags)
        result = call('verify','--directory',str(pub),*flags,raw=json.dumps(signed))
        self.assertTrue(result['ok'])
        self.assertEqual(result['keyid'], directory['keys'][0]['kid'])
        self.assertEqual(call('verify','--directory',str(pub),*flags,'--method','HEAD',
                              raw=json.dumps(signed),code=2)['error'],'invalid_signature')
        repeated = '{"Signature":"PRIVATE",' + json.dumps(signed)[1:]
        self.assertEqual(call('verify','--directory',str(pub),*flags,raw=repeated,code=2)['error'],'invalid_input')
        self.assertTrue(call('self-test')['replay_rejected'])
        call('init','--key',path,code=2)
        call('public','--key',path,'--key',path,code=2)
        call('sign','--unknown','PRIVATE',code=2)
