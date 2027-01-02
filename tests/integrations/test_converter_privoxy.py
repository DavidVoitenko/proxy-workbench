import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.converters.privoxy import convert

HEADER = "listen-address 127.0.0.1:8118\n"


class PrivoxyConverterTest(unittest.TestCase):
    def test_http(self):
        self.assertEqual(
            convert(["http://192.0.2.10:8080"]),
            HEADER + "forward / 192.0.2.10:8080",
        )

    def test_socks5(self):
        self.assertEqual(
            convert(["socks5://192.0.2.20:1080"]),
            HEADER + "forward-socks5t / 192.0.2.20:1080 .",
        )

    def test_first_usable_line_wins(self):
        self.assertEqual(
            convert([
                "", "https://192.0.2.30:8080", "bad line",
                "  socks5://proxy.example:1080/  ",
                "http://192.0.2.10:8080",
            ]),
            HEADER + "forward-socks5t / proxy.example:1080 .",
        )

    def test_ipv6_parent_uses_brackets(self):
        self.assertEqual(
            convert(["http://[2001:db8::1]:8080"]),
            HEADER + "forward / [2001:db8::1]:8080",
        )

    def test_safe_socks_login(self):
        self.assertEqual(
            convert(["socks5://u%73er:p%2Dss@proxy.example:1080"]),
            HEADER + "forward-socks5t / user:p-ss@proxy.example:1080 .",
        )

    def test_http_login_is_not_silently_dropped(self):
        self.assertEqual(
            convert([
                "http://user:password@proxy.example:8080",
                "http://another.example:8080",
            ]),
            HEADER + "forward / another.example:8080",
        )

    def test_malformed_and_unsupported_lines_are_skipped(self):
        lines = [
            "ftp://192.0.2.10:8080", "socks4://192.0.2.20:1080",
            "socks5h://192.0.2.30:1080", "http://192.0.2.10",
            "http://:8080", "http://192.0.2.10:99999", "http://192.0.2.10:0",
            "http://192.0.2.10:nope", "http://192.0.2.10:8080/path",
            "http://192.0.2.10:8080?x=1", "http://[2001:db8::1]bad:8080",
            "http://-proxy.example:8080", "http://999.0.0.1:8080",
            "http://proxy.example..:8080", "http://0.0.0.0:8080",
            "http://192.0.2.10:8080",
        ]
        self.assertEqual(convert(lines), HEADER + "forward / 192.0.2.10:8080")

    def test_a_line_cannot_rewrite_the_config(self):
        lines = [
            "http://192.0.2.10:8080\nforward / .",
            "http://evil.example%0aforward%20/%20.:8080",
            "http://192.0.2.10:8080#forward / .",
            "http://evil.example;:8080",
            "socks5://user:p%0aforward%20/%20.@proxy.example:1080",
            "socks5://user:p%20ss@proxy.example:1080",
            "socks5://user:p%40ss@proxy.example:1080",
            "socks5://u%3Aser:pass@proxy.example:1080",
            "socks5://user:p%23ss@proxy.example:1080",
            "socks5://user:p%5Css@proxy.example:1080",
            "socks5://:pass@proxy.example:1080",
            "socks5://" + "u" * 256 + ":pass@proxy.example:1080",
            "http://192.0.2.10:8080",
        ]
        self.assertEqual(convert(lines), HEADER + "forward / 192.0.2.10:8080")

    def test_no_usable_proxy_raises(self):
        for lines in ([], ["", "bad line"], ["http://192.0.2.10:0"]):
            with self.subTest(lines=lines), self.assertRaisesRegex(ValueError, "no usable"):
                convert(lines)

    def run_cli(self, data):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "proxies.txt"
            path.write_text(data, encoding="utf-8")
            return subprocess.run(
                [sys.executable, "examples/converters/privoxy.py", str(path)],
                capture_output=True, text=True, check=False,
            )

    def test_cli_mixed_input(self):
        result = self.run_cli("bad line\nhttp://192.0.2.10:8080\nsocks5://192.0.2.20:1080\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, HEADER + "forward / 192.0.2.10:8080\n")
        self.assertEqual(result.stderr, "")

    def test_cli_empty_or_invalid_input_does_not_emit_direct_config(self):
        for data in ("", "bad line\nhttp://192.0.2.10:99999\n"):
            with self.subTest(data=data):
                result = self.run_cli(data)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn("no usable", result.stderr.lower())


if __name__ == "__main__":
    unittest.main()
