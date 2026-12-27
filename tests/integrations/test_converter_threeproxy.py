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
nscache 65536
auth iponly
allow *
parent 334 http 192.0.2.10 8080
parent 333 socks5 192.0.2.20 1080
parent 333 socks4 192.0.2.30 4145
proxy -p3128 -i127.0.0.1"""

UNUSABLE = [
    "http://192.0.2.10",
    "http://192.0.2.10:port",
    "http://192.0.2.10:99999",
    "http://[2001:db8::1:8080",
    "192.0.2.10:8080",
    "https://192.0.2.10:8080",
    "http://user:secret@192.0.2.10:8080",
    "socks5://user@192.0.2.10:1080",
    "socks4://:secret@192.0.2.10:1080",
    "http://@example.org:8080",
    "http://bad..example:80",
    "http://example.org:0",
    "http://0.0.0.0:80",
    "http://0x0:80",
    "http://[::1]junk:8080",
    "http://[::]:80",
    "http://[fe80::1%25eth0]:80",
    "http://192.0.2.10:8080/path",
    "http://192.0.2.10:8080?query",
    "http://192.0.2.10:8080#fragment",
    "http://exa\tmple.org:80",
    "http://exa\nmple.org:80",
]


def shares(count):
    config = convert(f"http://192.0.2.10:{port}" for port in range(1, count + 1))
    return [int(line.split()[1]) for line in config.splitlines() if line.startswith("parent ")]


def run_cli(lines):
    with tempfile.TemporaryDirectory() as folder:
        proxies = Path(folder) / "proxies.txt"
        proxies.write_bytes(lines if isinstance(lines, bytes) else "\r\n".join(lines).encode())
        return subprocess.run([sys.executable, threeproxy.__file__, str(proxies)],
                              capture_output=True, text=True, timeout=30)


class ThreeproxyConverterTests(unittest.TestCase):
    def test_converts_example(self):
        self.assertEqual(convert(LINES), EXPECTED)

    def test_blank_lines_are_skipped(self):
        self.assertEqual(convert(["", LINES[0] + "\n", "   ", *LINES[1:]]), EXPECTED)

    def test_no_usable_proxy_denies_all(self):
        for lines in ([], ["", "   "], UNUSABLE):
            with self.subTest(lines=lines):
                self.assertEqual(convert(lines), "nscache 65536\nauth iponly\ndeny *\nproxy -p3128 -i127.0.0.1")

    def test_shares_add_up_to_1000(self):
        for count in (1, 2, 3, 7, 999, 1000, 1001):
            with self.subTest(count=count):
                weights = shares(count)
                self.assertEqual(len(weights), min(count, 1000))
                self.assertEqual(sum(weights), 1000)
                self.assertGreater(min(weights), 0)

    def test_first_lines_get_the_remainder(self):
        self.assertEqual(shares(7), [143] * 6 + [142])

    def test_unusable_lines_are_skipped(self):
        self.assertEqual(convert([*UNUSABLE, *LINES]), EXPECTED)

    def test_a_line_cannot_change_the_config(self):
        lines = ["http://$passwords:8080", "http://192.0.2.10 1 admin:8080", 'http://"a":8080']
        self.assertEqual(convert([*lines, *LINES]), EXPECTED)

    def test_ipv6_and_duplicates_share_one_group(self):
        lines = ["http://[2001:0db8::1]:8080", "http://[2001:db8::1]:8080/",
                 "SOCKS5H://Proxy.Example:1080", "socks5://proxy.example:1080"]
        self.assertEqual(convert(lines).splitlines()[3:-1], [
            "parent 500 http 2001:db8::1 8080",
            "parent 500 socks5 proxy.example 1080",
        ])

    def test_duplicates_do_not_consume_the_limit(self):
        lines = [LINES[0]] * 1001 + [f"http://proxy.example:{i}" for i in range(1, 1001)]
        config = convert(lines)
        self.assertIn("parent 1 http proxy.example 999\n", config)
        self.assertNotIn("proxy.example 1000\n", config)

    def test_invalid_utf8_never_prints_the_input(self):
        result = run_cli(b"http://user:secret@example.org:80\r\n\xff")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertNotIn("secret", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_command_line_prints_the_config(self):
        result = run_cli(LINES)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, EXPECTED + "\n")

    def test_command_line_fails_without_a_usable_proxy(self):
        for lines in ([], UNUSABLE):
            with self.subTest(lines=lines):
                result = run_cli(lines)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr,
                                 "Error: no usable proxies found, so no config was made\n")


if __name__ == "__main__":
    unittest.main()
