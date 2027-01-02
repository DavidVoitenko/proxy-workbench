import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from examples.converters.tinyproxy import convert, main

HEADER = "Listen 127.0.0.1\nPort 8888\nAllow 127.0.0.1\n"


class TinyproxyConverterTest(unittest.TestCase):
    def test_http(self):
        self.assertEqual(
            convert(["http://192.0.2.10:8080"]),
            HEADER + "Upstream http 192.0.2.10:8080",
        )

    def test_socks5(self):
        self.assertEqual(
            convert(["socks5://proxy.example:1080/"]),
            HEADER + "Upstream socks5 proxy.example:1080",
        )

    def test_ipv6(self):
        self.assertEqual(convert(["socks5://[2001:db8::1]:1080"]),
                         HEADER + "Upstream socks5 [2001:db8::1]:1080")
        self.assertEqual(convert(["http://user:pass@[2001:db8::1]:8080"]),
                         HEADER + "Upstream http user:pass@[2001:db8::1]:8080")

    def test_safe_credentials(self):
        for scheme in ("http", "socks5"):
            with self.subTest(scheme=scheme):
                self.assertEqual(convert([f"{scheme}://u%73er:pass-1@proxy.example:8080"]),
                                 HEADER + f"Upstream {scheme} user:pass-1@proxy.example:8080")

    def test_first_usable_proxy_is_the_only_default(self):
        self.assertEqual(
            convert([" ", "bad line", "http://192.0.2.10:8080", "socks5://192.0.2.20:1080"]),
            HEADER + "Upstream http 192.0.2.10:8080",
        )

    def test_invalid_lines_are_skipped(self):
        invalid = [
            "https://proxy.example:8080", "socks4://proxy.example:1080",
            "socks5h://proxy.example:1080", "http://proxy.example",
            "http://proxy.example:0", "http://proxy.example:99999",
            "http://proxy.example:notaport", "http://:8080", "bad line",
            "http://proxy.example:8080/path", "http://proxy.example:8080?x=1",
            "http://proxy.example:8080#fragment", "http://user@proxy.example:8080",
            "http://user:p%40ss@proxy.example:8080", "http://user:pass%FF@proxy.example:8080",
            "http://[::]:8080", "http://[fe80::1%25eth0]:8080", "http://[2001:db8::1]evil:8080",
            "http://0.0.0.0:8080", "http://999.0.0.1:8080", "http://-bad.example:8080",
        ]
        for line in invalid:
            with self.subTest(line=line):
                self.assertEqual(convert([line]), "")

    def test_a_line_cannot_rewrite_the_config(self):
        invalid = [
            "http://proxy.example:8080\nListen 0.0.0.0",
            "http://proxy.example%0aListen%200.0.0.0:8080",
            "http://proxy.example;Listen:8080",
            "http://proxy.example\\Listen:8080",
            "http://proxy.example:8080#Listen 0.0.0.0",
            "http://user:p%0aListen%200.0.0.0@proxy.example:8080",
        ]
        self.assertEqual(convert(invalid), "")
        self.assertEqual(convert(invalid + ["http://192.0.2.10:8080"]),
                         HEADER + "Upstream http 192.0.2.10:8080")

    def test_no_usable_proxy_prints_only_error(self):
        for contents in ("", "not a proxy\nhttp://proxy.example:99999\n"):
            with self.subTest(contents=contents), tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / "proxies.txt"
                source.write_text(contents, encoding="utf-8")
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    self.assertEqual(main([str(source)]), 1)
                self.assertEqual(out.getvalue(), "")
                self.assertIn("no usable", err.getvalue())

    def test_cli_emits_config(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "proxies.txt"
            source.write_text("http://192.0.2.10:8080\n", encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(main([str(source)]), 0)
            self.assertEqual(out.getvalue(), HEADER + "Upstream http 192.0.2.10:8080\n")
            self.assertEqual(err.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
