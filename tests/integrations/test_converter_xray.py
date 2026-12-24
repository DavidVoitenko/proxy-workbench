import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.converters import xray
from examples.converters.xray import convert

LINES = [
    "http://192.0.2.10:8080",
    "socks5://192.0.2.20:1080",
    "socks4://192.0.2.30:4145",
]

EXPECTED = """\
{
  "inbounds": [
    {
      "listen": "127.0.0.1",
      "port": 1080,
      "protocol": "socks"
    }
  ],
  "outbounds": [
    {
      "tag": "free-1",
      "protocol": "http",
      "settings": {
        "address": "192.0.2.10",
        "port": 8080
      }
    },
    {
      "tag": "free-2",
      "protocol": "socks",
      "settings": {
        "address": "192.0.2.20",
        "port": 1080
      }
    }
  ],
  "routing": {
    "balancers": [
      {
        "tag": "free",
        "selector": [
          "free-"
        ]
      }
    ],
    "rules": [
      {
        "network": "tcp",
        "balancerTag": "free"
      }
    ]
  }
}"""


def outbounds(lines):
    return json.loads(convert(lines))["outbounds"]


class XrayConverterTests(unittest.TestCase):
    def test_converts_example_and_skips_socks4(self):
        self.assertEqual(convert(LINES), EXPECTED)

    def test_blank_lines_are_skipped(self):
        self.assertEqual(convert(["", LINES[0] + "\n", "   ", *LINES[1:]]), EXPECTED)

    def test_empty_file_has_no_outbounds(self):
        self.assertEqual(outbounds([]), [])

    def test_malformed_lines_are_skipped(self):
        lines = ["http://192.0.2.10", "http://192.0.2.10:port", "http://192.0.2.10:99999",
                 "http://[2001:db8::1:8080", "192.0.2.10:8080"]
        self.assertEqual(outbounds(lines), [])

    def test_ipv6_address_has_no_brackets(self):
        self.assertEqual(outbounds(["socks5://[2001:db8::1]:1080"])[0]["settings"],
                         {"address": "2001:db8::1", "port": 1080})

    def test_login_is_decoded(self):
        self.assertEqual(outbounds(["http://user:p%40ss@192.0.2.10:8080"])[0]["settings"],
                         {"address": "192.0.2.10", "port": 8080, "user": "user", "pass": "p@ss"})

    def test_command_line_prints_the_config(self):
        with tempfile.TemporaryDirectory() as folder:
            proxies = Path(folder) / "proxies.txt"
            proxies.write_text("\n".join(LINES), encoding="utf-8")
            result = subprocess.run([sys.executable, xray.__file__, str(proxies)],
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, EXPECTED + "\n")


if __name__ == "__main__":
    unittest.main()
