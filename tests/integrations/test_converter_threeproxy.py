import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.converters import threeproxy
from examples.converters.threeproxy import convert

LINES = [
    "http://192.0.2.10:8080",
    "socks5://192.0.2.20:1080",
    "socks4://192.0.2.30:4145",
]

EXPECTED = """\
auth iponly
allow *
parent 334 connect 192.0.2.10 8080
parent 333 socks5 192.0.2.20 1080
parent 333 socks4 192.0.2.30 4145
proxy -i127.0.0.1 -p3128"""

EMPTY = "auth iponly\nallow *\nproxy -i127.0.0.1 -p3128"


def shares(count):
    config = convert(["http://192.0.2.10:8080"] * count)
    return [int(line.split()[1]) for line in config.splitlines() if line.startswith("parent ")]


class ThreeproxyConverterTests(unittest.TestCase):
    def test_converts_example(self):
        self.assertEqual(convert(LINES), EXPECTED)

    def test_blank_lines_are_skipped(self):
        self.assertEqual(convert(["", LINES[0] + "\n", "   ", *LINES[1:]]), EXPECTED)

    def test_empty_file_has_no_parents(self):
        self.assertEqual(convert([]), EMPTY)

    def test_shares_add_up_to_1000(self):
        for count in (1, 2, 3, 7, 999, 1000, 1001):
            with self.subTest(count=count):
                self.assertEqual(sum(shares(count)), 1000)
                self.assertGreater(min(shares(count)), 0)

    def test_first_lines_get_the_remainder(self):
        self.assertEqual(shares(7), [143] * 6 + [142])

    def test_unusable_lines_are_skipped(self):
        lines = ["http://192.0.2.10", "http://192.0.2.10:port", "http://192.0.2.10:99999",
                 "http://[2001:db8::1:8080", "192.0.2.10:8080", "https://192.0.2.10:8080",
                 "http://user:secret@192.0.2.10:8080"]
        self.assertEqual(convert(lines), EMPTY)

    def test_a_line_cannot_change_the_config(self):
        lines = ["http://$passwords:8080", "http://192.0.2.10 1 admin:8080", 'http://"a":8080']
        self.assertEqual(convert(lines), EMPTY)

    def test_command_line_prints_the_config(self):
        with tempfile.TemporaryDirectory() as folder:
            proxies = Path(folder) / "proxies.txt"
            proxies.write_text("\n".join(LINES), encoding="utf-8")
            result = subprocess.run([sys.executable, threeproxy.__file__, str(proxies)],
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, EXPECTED + "\n")


if __name__ == "__main__":
    unittest.main()
