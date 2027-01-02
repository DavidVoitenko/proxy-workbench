import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.converters import markdown
from examples.converters.markdown import convert

LINES = [
    "http://192.0.2.10:8080",
    "socks5://192.0.2.20:1080",
    "socks4://192.0.2.30:4145",
]

HEADER = "| Type | Address | Port |\n| --- | --- | --- |"

EXPECTED = HEADER + """
| http | 192.0.2.10 | 8080 |
| socks5 | 192.0.2.20 | 1080 |
| socks4 | 192.0.2.30 | 4145 |"""


class MarkdownConverterTests(unittest.TestCase):
    def test_converts_example_in_order(self):
        self.assertEqual(convert(LINES), EXPECTED)

    def test_https_and_socks5h_are_kept(self):
        self.assertEqual(
            convert(["https://192.0.2.40:8443", "socks5h://example.invalid:1080",
                     "ftp://192.0.2.50:21"]),
            HEADER + "\n| https | 192.0.2.40 | 8443 |"
            "\n| socks5h | example.invalid | 1080 |",
        )

    def test_new_schemes_do_not_reveal_login(self):
        self.assertEqual(
            convert(["https://user:secret@192.0.2.40:8443",
                     "socks5h://user:secret@example.invalid:1080"]),
            HEADER + "\n| https | 192.0.2.40 | 8443 |"
            "\n| socks5h | example.invalid | 1080 |",
        )

    def test_blank_lines_are_skipped(self):
        self.assertEqual(convert(["", LINES[0] + "\n", "   ", *LINES[1:]]), EXPECTED)

    def test_empty_file_has_only_the_header(self):
        self.assertEqual(convert([]), HEADER)

    def test_malformed_lines_are_skipped(self):
        lines = ["http://192.0.2.10", "http://192.0.2.10:port", "http://192.0.2.10:99999",
                 "http://[2001:db8::1:8080", "192.0.2.10:8080"]
        self.assertEqual(convert(lines), HEADER)

    def test_login_is_left_out(self):
        self.assertEqual(convert(["http://user:secret@192.0.2.10:8080"]),
                         HEADER + "\n| http | 192.0.2.10 | 8080 |")

    def test_command_line_prints_the_table(self):
        with tempfile.TemporaryDirectory() as folder:
            proxies = Path(folder) / "proxies.txt"
            proxies.write_text("\n".join([*LINES, "https://192.0.2.40:8443",
                                          "socks5h://example.invalid:1080"]), encoding="utf-8")
            result = subprocess.run([sys.executable, markdown.__file__, str(proxies)],
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, EXPECTED + "\n| https | 192.0.2.40 | 8443 |"
                         "\n| socks5h | example.invalid | 1080 |\n")


if __name__ == "__main__":
    unittest.main()
