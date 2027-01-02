import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.converters import telegram
from examples.converters.telegram import convert


class TestTelegramConverter(unittest.TestCase):

    def test_example(self):
        lines = [
            "http://192.0.2.10:8080",
            "socks5://192.0.2.20:1080",
            "socks4://192.0.2.30:4145",
        ]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080",
        )

    def test_socks5h_uses_the_same_link_format_as_socks5(self):
        self.assertEqual(
            convert(["socks5h://example.invalid:1080", "http://192.0.2.10:8080",
                     "https://192.0.2.10:8443", "socks4://192.0.2.30:4145"]),
            "https://t.me/socks?server=example.invalid&port=1080",
        )

    def test_socks5h_keeps_encoded_credentials(self):
        self.assertEqual(
            convert(["socks5h://al%40ice:p%2Fw@example.invalid:1080"]),
            "https://t.me/socks?server=example.invalid&port=1080"
            "&user=al%40ice&pass=p%2Fw",
        )

    def test_socks5h_malformed_lines_are_skipped(self):
        self.assertEqual(
            convert(["socks5h://example.invalid", "socks5h://example.invalid:99999",
                     "socks5h://:1080", "socks5h://[bad:1080"]),
            "",
        )

    def test_command_line_converts_socks5h(self):
        with tempfile.TemporaryDirectory() as folder:
            proxies = Path(folder) / "proxies.txt"
            proxies.write_text("socks5h://example.invalid:1080\n"
                               "https://192.0.2.10:8443\n", encoding="utf-8")
            result = subprocess.run([sys.executable, telegram.__file__, str(proxies)],
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "https://t.me/socks?server=example.invalid&port=1080\n")

    def test_blank_lines(self):
        lines = [
            "",
            "   ",
            "socks5://192.0.2.20:1080",
            "",
        ]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080",
        )

    def test_empty_file(self):
        self.assertEqual(convert([]), "")

    def test_credentials_are_kept(self):
        lines = ["socks5://alice:secret@192.0.2.20:1080"]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080"
            "&user=alice&pass=secret",
        )

    def test_encoded_credentials_are_not_double_encoded(self):
        lines = ["socks5://al%40ice:p%2Fw@192.0.2.20:1080"]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080"
            "&user=al%40ice&pass=p%2Fw",
        )

    def test_broken_line_is_skipped(self):
        lines = [
            "socks5://[bad:1080",
            "socks5://192.0.2.20:1080",
        ]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080",
        )


if __name__ == "__main__":
    unittest.main()
