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

    def test_puppeteer_example_passes_node_syntax_check(self):
        path = EXAMPLES / 'puppeteer.mjs'
        result = subprocess.run(
            ['node', '--check', str(path)],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


if __name__ == '__main__':
    unittest.main()
