import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.converters import playwright
from examples.converters.playwright import convert

LINES = [
    "http://192.0.2.10:8080",
    "socks5://192.0.2.20:1080",
    "socks4://192.0.2.30:4145",
]

EXPECTED = """\
[
  {
    "server": "http://192.0.2.10:8080"
  },
  {
    "server": "socks5://192.0.2.20:1080"
  }
]"""


class PlaywrightConverterTest(unittest.TestCase):
    def test_example(self):
        self.assertEqual(convert(LINES), EXPECTED)

    def test_blank_line(self):
        self.assertEqual(
            convert(["", LINES[0] + "\n", "   ", *LINES[1:]]),
            EXPECTED,
        )

    def test_empty_file(self):
        self.assertEqual(convert([]), "[]")

    def test_https_socks5h_and_ipv6(self):
        lines = [
            "https://192.0.2.40:8443",
            "socks5h://192.0.2.50:1080",
            "socks5://[2001:db8::1]:1080",
        ]
        self.assertEqual(
            json.loads(convert(lines)),
            [
                {"server": "https://192.0.2.40:8443"},
                {"server": "socks5://192.0.2.50:1080"},
                {"server": "socks5://[2001:db8::1]:1080"},
            ],
        )

    def test_malformed_and_unsupported_lines_are_skipped(self):
        lines = [
            "socks4://192.0.2.30:4145",
            "http://192.0.2.10",
            "http://192.0.2.10:notaport",
            "http://192.0.2.10:99999",
            "http://:8080",
            "http://192.0.2.10:8080;echo hacked",
            "not a proxy",
        ]
        self.assertEqual(json.loads(convert(lines)), [])

    def test_command_line_prints_json(self):
        with tempfile.TemporaryDirectory() as folder:
            proxies = Path(folder) / "proxies.txt"
            proxies.write_text("\n".join(LINES), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, playwright.__file__, str(proxies)],
                capture_output=True,
                text=True,
                timeout=30,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, EXPECTED + "\n")


if __name__ == "__main__":
    unittest.main()
