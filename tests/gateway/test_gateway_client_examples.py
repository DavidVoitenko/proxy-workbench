"""Static checks and Node syntax validation for local gateway client examples."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / 'examples' / 'gateway-clients'
CODE_FILES = (
    'GatewayClient.java',
    'GatewayClient.cs',
    'gateway_client.php',
    'puppeteer.mjs',
)
FORBIDDEN_PATTERNS = (
    re.compile(r'CURLOPT_SSL_VERIFYPEER\s*=>\s*false', re.IGNORECASE),
    re.compile(r'CURLOPT_SSL_VERIFYHOST\s*=>\s*(?:0|false)', re.IGNORECASE),
    re.compile(r'rejectUnauthorized\s*:\s*false', re.IGNORECASE),
    re.compile(r'ServerCertificateCustomValidationCallback', re.IGNORECASE),
    re.compile(r'password\s*=\s*["\'][^"\']+["\']', re.IGNORECASE),
    re.compile(r'token\s*=\s*["\'][^"\']+["\']', re.IGNORECASE),
)


class GatewayClientExamplesTests(unittest.TestCase):
    def test_all_examples_and_readme_exist_with_env_settings_and_no_secrets(self):
        readme = EXAMPLES / 'README.md'
        self.assertTrue(readme.is_file())
        readme_text = readme.read_text(encoding='utf-8')
        self.assertIn('PROXY_WORKBENCH_GATEWAY', readme_text)
        self.assertIn('PROXY_WORKBENCH_GATEWAY_TOKEN', readme_text)

        for name in CODE_FILES:
            with self.subTest(file=name):
                path = EXAMPLES / name
                self.assertTrue(path.is_file())
                text = path.read_text(encoding='utf-8')
                self.assertIn('127.0.0.1:8899', text)
                self.assertIn('PROXY_WORKBENCH_GATEWAY', text)
                self.assertIn('PROXY_WORKBENCH_GATEWAY_TOKEN', text)
                for pattern in FORBIDDEN_PATTERNS:
                    self.assertIsNone(pattern.search(text), f'{name} matched {pattern.pattern}')

    def test_java_authenticator_checks_proxy_type_and_endpoint_before_answering(self):
        source = (EXAMPLES / 'GatewayClient.java').read_text(encoding='utf-8')
        handler = source.split('getPasswordAuthentication()', 1)[1].split('new PasswordAuthentication', 1)[0]
        self.assertIn('getRequestorType() != RequestorType.PROXY', handler)
        self.assertIn('getRequestingHost()', handler)
        self.assertIn('getRequestingPort()', handler)
        self.assertIn('return null', handler)

    def test_puppeteer_only_answers_one_challenge_from_the_configured_proxy(self):
        example = (EXAMPLES / 'puppeteer.mjs').read_text(encoding='utf-8')
        script = """
          import assert from 'node:assert/strict';
          const events = {};
          const answers = [];
          const session = {
            on(name, fn) { events[name] = fn; },
            async send(method, params) {
              if (method === 'Fetch.continueWithAuth') answers.push(params.authChallengeResponse.response);
            },
          };
          const page = {
            async authenticate() { assert.fail('unscoped site authentication'); },
            async createCDPSession() { return session; },
            async goto() {
              for (const [source, origin] of [
                ['Server', 'https://example.com'], ['Proxy', 'http://127.0.0.1:8080'],
                ['Proxy', 'http://127.0.0.1:8899'], ['Proxy', 'http://127.0.0.1:8899'],
              ]) {
                await events['Fetch.authRequired']({requestId: origin, authChallenge: {source, origin}});
              }
              return null;
            },
          };
          const puppeteer = { launch: async () => ({newPage: async () => page, close: async () => {}}) };
          const process = {env: {PROXY_WORKBENCH_GATEWAY_TOKEN: 'fixture'}};
        """ + example.replace("import puppeteer from 'puppeteer';", '') + """
          assert.deepEqual(answers, ['CancelAuth', 'CancelAuth', 'ProvideCredentials', 'CancelAuth']);
        """
        result = subprocess.run(['node', '--input-type=module'], input=script, capture_output=True,
                                text=True, encoding='utf-8', timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_puppeteer_example_passes_node_syntax_check(self):
        path = EXAMPLES / 'puppeteer.mjs'
        result = subprocess.run(
            ['node', '--check', str(path)],
            capture_output=True, text=True, encoding='utf-8', timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


if __name__ == '__main__':
    unittest.main()
