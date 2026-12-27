import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.converters import threeproxy, zeroomega
from examples.converters.zeroomega import convert

EXAMPLE = [
    "http://192.0.2.10:8080",
    "socks5://192.0.2.20:1080",
    "socks4://192.0.2.30:4145",
]

EXPECTED = """\
{
  "schemaVersion": 2,
  "+p1": {
    "name": "p1",
    "profileType": "FixedProfile",
    "color": "#99ccee",
    "fallbackProxy": {
      "scheme": "http",
      "host": "192.0.2.10",
      "port": 8080
    },
    "bypassList": []
  },
  "+p2": {
    "name": "p2",
    "profileType": "FixedProfile",
    "color": "#99ccee",
    "fallbackProxy": {
      "scheme": "socks5",
      "host": "192.0.2.20",
      "port": 1080
    },
    "bypassList": []
  },
  "+p3": {
    "name": "p3",
    "profileType": "FixedProfile",
    "color": "#99ccee",
    "fallbackProxy": {
      "scheme": "socks4",
      "host": "192.0.2.30",
      "port": 4145
    },
    "bypassList": []
  }
}"""


class TestZeroOmegaConverter(unittest.TestCase):

    def test_example(self):
        self.assertEqual(convert(EXAMPLE), EXPECTED)

    def test_blank_lines(self):
        lines = [
            "http://192.0.2.10:8080",
            "",
            "   ",
            "socks5://192.0.2.20:1080",
        ]

        self.assertEqual(
            convert(lines),
            EXPECTED.replace(
                """,
  "+p3": {
    "name": "p3",
    "profileType": "FixedProfile",
    "color": "#99ccee",
    "fallbackProxy": {
      "scheme": "socks4",
      "host": "192.0.2.30",
      "port": 4145
    },
    "bypassList": []
  }""",
                "",
            ),
        )

    def test_empty_file(self):
        self.assertEqual(
            convert([]),
            "{\n  \"schemaVersion\": 2\n}",
        )

    def test_http_login_is_kept(self):
        document = json.loads(convert(["http://user:pw@192.0.2.10:8080"]))

        profile = document["+p1"]
        self.assertEqual(
            profile["fallbackProxy"],
            {"scheme": "http", "host": "192.0.2.10", "port": 8080},
        )
        self.assertEqual(
            profile["auth"],
            {"fallbackProxy": {"username": "user", "password": "pw"}},
        )

    def test_http_login_is_percent_decoded(self):
        document = json.loads(convert(["http://us%40er:p%40ss@192.0.2.10:8080"]))

        profile = document["+p1"]
        self.assertEqual(
            profile["auth"],
            {"fallbackProxy": {"username": "us@er", "password": "p@ss"}},
        )

    def test_socks_login_is_skipped(self):
        self.assertEqual(
            convert(["socks5://user:pw@192.0.2.20:1080"]),
            "{\n  \"schemaVersion\": 2\n}",
        )

    def test_port_zero_is_skipped(self):
        self.assertEqual(
            convert(["http://192.0.2.1:0"]),
            "{\n  \"schemaVersion\": 2\n}",
        )

    def test_ipv6_and_distinct_logins(self):
        document = json.loads(convert([
            "http://[2001:0db8::1]:8080/",
            "http://[2001:db8::1]:8080",
            "http://user:p%40ss@[2001:db8::1]:8080",
            "http://user:p%40ss@[2001:0db8::1]:8080",
            "http://user:other@[2001:db8::1]:8080",
        ]))
        self.assertEqual(list(document), ["schemaVersion", "+p1", "+p2", "+p3"])
        self.assertNotIn("auth", document["+p1"])
        self.assertEqual(document["+p1"]["fallbackProxy"]["host"], "[2001:db8::1]")
        self.assertEqual(document["+p2"]["auth"]["fallbackProxy"]["password"], "p@ss")
        self.assertEqual(document["+p3"]["auth"]["fallbackProxy"]["password"], "other")

    def test_malformed_lines_do_not_become_profiles(self):
        invalid = [
            "http://[::1:8080", "http://[fe80::1%25eth0]:8080",
            "http://[::1]junk:8080", "http://0x0:80",
            "http://[::]:80", "http://0.0.0.0:80", "http://999.0.2.1:80",
            "http://bad..host:8080", "http://bad host:8080", "http://bad\thost:80",
            "http://example.org:80/path", "http://example.org:80?q", "http://example.org:80#",
            "http://example.org:99999", "http://example.org:port", "http://example.org",
            "http://:secret@example.org:80", "http://@example.org:80",
            "http://user:%ff@example.org:80", "http://user:p%0Ass@example.org:80",
            "http://u%3Aser:pw@example.org:80", "http://user:p%xx@example.org:80",
            "http://user:p@ss@example.org:80", "socks4://user@example.org:1080",
            "not a URL", "ftp://example.org:80",
        ]
        self.assertEqual(convert([*invalid, *EXAMPLE]), EXPECTED)

    def test_cli_writes_one_backup_and_no_password_in_errors(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "proxies.txt"
            command = [sys.executable, zeroomega.__file__, str(source)]
            source.write_bytes(b"\xef\xbb\xbf" + "\r\n".join(EXAMPLE * 2).encode())
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, EXPECTED + "\n", ""))
            for data in (b"", b"socks5://user:secret@example.org:80", b"http://user:secret@example.org:80\r\n\xff"):
                with self.subTest(data=data):
                    source.write_bytes(data)
                    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
                    self.assertEqual((result.returncode, result.stdout), (1, ""))
                    self.assertIn("Error:", result.stderr)
                    self.assertNotIn("secret", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)


class ConverterCommandLineTests(unittest.TestCase):
    def test_help_usage_and_read_error(self):
        for converter in (threeproxy, zeroomega):
            command = [sys.executable, converter.__file__]
            for args, status in ((["--help"], 0), ([], 2), (["a", "b"], 2),
                                 (["http://user:secret@example.org:80"], 1)):
                with self.subTest(converter=converter.__name__, args=args):
                    result = subprocess.run([*command, *args], capture_output=True, text=True, timeout=30)
                    self.assertEqual(result.returncode, status)
                    self.assertNotIn("secret", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    if status == 0:
                        self.assertIn("Usage:", result.stdout)
                        self.assertEqual(result.stderr, "")
                    else:
                        self.assertEqual(result.stdout, "")
                        self.assertIn("Usage:" if status == 2 else "Error:", result.stderr)


if __name__ == "__main__":
    unittest.main()
