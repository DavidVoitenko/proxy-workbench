"""Static checks and Node syntax validation for local gateway client examples."""
from __future__ import annotations

import base64
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / 'examples' / 'gateway-clients'
OTHER_LANGUAGES = ROOT / 'docs' / 'automation' / 'clients-other-languages.md'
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

    def test_java_guide_matches_standalone_and_documents_basic_tunneling(self):
        guide = OTHER_LANGUAGES.read_text(encoding='utf-8')
        section = guide.split('\n## Java\n', 1)[1].split('\n## ', 1)[0]
        source = section.split('```java\n', 1)[1].split('\n```', 1)[0] + '\n'
        example = (EXAMPLES / 'GatewayClient.java').read_text(encoding='utf-8')
        self.assertEqual(source.replace('public class Main', 'public class GatewayClient'), example)
        self.assertIn('new PasswordAuthentication("workbench", token.toCharArray())', source)
        self.assertIn('https://example.org/', source)
        self.assertIn('java -Djdk.http.auth.tunneling.disabledSchemes= Main.java', section)
        self.assertIn('407', section)
        self.assertIn('java -Djdk.http.auth.tunneling.disabledSchemes= GatewayClient.java',
                      (EXAMPLES / 'README.md').read_text(encoding='utf-8'))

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


def _lua_example() -> str:
    text = OTHER_LANGUAGES.read_text(encoding='utf-8')
    section = text.split('\n## Lua\n', 1)[1].split('\n## ', 1)[0]
    return section.split('```lua\n', 1)[1].split('\n```', 1)[0] + '\n'


def _lua_binary() -> str | None:
    for name in ('lua5.4', 'lua5.3', 'lua'):
        path = shutil.which(name)
        if path is None:
            continue
        probe = subprocess.run([path, '-e', 'require("socket"); require("mime"); require("ssl")'],
                               capture_output=True, timeout=15)
        if probe.returncode == 0:
            return path
    return None


class LuaGatewayExampleTests(unittest.TestCase):
    def test_example_reads_settings_from_the_environment_and_never_prints_the_password(self):
        source = _lua_example()
        self.assertIn('os.getenv("PROXY_WORKBENCH_GATEWAY_TOKEN")', source)
        self.assertIn('os.getenv("PROXY_WORKBENCH_GATEWAY_PORT")', source)
        self.assertIn('"workbench:" .. token', source)
        self.assertIn('verify = "peer"', source)
        self.assertNotIn('verify = "none"', source)
        self.assertIsNone(re.search(r'token\s*=\s*"[^"]+"', source))
        for line in source.splitlines():
            if re.search(r'\b(print|write|error|assert)\b', line):
                self.assertNotRegex(line, r'\btoken\b', line)
        for message in ('Start the gateway first', 'check PROXY_WORKBENCH_GATEWAY_TOKEN'):
            self.assertIn(message, source)

    def test_example_checks_the_certificate_name_and_every_step_has_a_clear_message(self):
        source = _lua_example()
        self.assertIn('getpeercertificate()', source)
        self.assertIn('2.5.29.17', source)
        self.assertIn('is not issued for', source)
        self.assertNotIn('assert(', source)

    def test_gateway_refusal_prints_the_status_and_exits_with_one(self):
        lua = _lua_binary()
        if lua is None:
            self.skipTest('Lua with LuaSocket and LuaSec is not installed')
        token = 'fixture-password-9d1c'
        for password in (token, ''):
            with self.subTest(password=bool(password)):
                received = []
                server = socket.socket()
                server.bind(('127.0.0.1', 0))
                server.listen(1)

                def serve():
                    conn, _ = server.accept()
                    with conn:
                        data = b''
                        while b'\r\n\r\n' not in data:
                            data += conn.recv(4096)
                        received.append(data.decode('latin-1'))
                        conn.sendall(b'HTTP/1.1 407 Proxy Authentication Required\r\n'
                                     b'Content-Length: 0\r\n\r\n')

                thread = threading.Thread(target=serve, daemon=True)
                thread.start()
                with tempfile.TemporaryDirectory() as folder:
                    script = Path(folder) / 'gateway.lua'
                    script.write_text(_lua_example(), encoding='utf-8')
                    env = {'PATH': '/usr/bin:/bin', 'PROXY_WORKBENCH_GATEWAY_PORT': str(server.getsockname()[1])}
                    if password:
                        env['PROXY_WORKBENCH_GATEWAY_TOKEN'] = password
                    result = subprocess.run([lua, str(script)], env=env, capture_output=True,
                                            text=True, timeout=30)
                thread.join(5)
                server.close()
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertTrue(result.stdout.startswith('HTTP/1.1 407'), result.stdout)
                self.assertIn('407', result.stderr)
                self.assertNotIn(token, result.stdout + result.stderr)
                self.assertIn('CONNECT example.org:443 HTTP/1.1', received[0])
                login = base64.b64encode(f'workbench:{token}'.encode()).decode()
                self.assertEqual(f'Proxy-Authorization: Basic {login}' in received[0], bool(password))


if __name__ == '__main__':
    unittest.main()
