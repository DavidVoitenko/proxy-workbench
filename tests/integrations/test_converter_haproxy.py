import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.converters.haproxy import convert


class HAProxyConverterTest(unittest.TestCase):
    def test_http_proxies_become_checked_servers_in_input_order(self):
        config = convert(["http://192.0.2.10:8080", "http://proxy.example:3128"])
        self.assertIn("frontend proxy_frontend\n    bind 127.0.0.1:3128", config)
        self.assertIn("    mode tcp", config)
        self.assertIn("    default_backend proxy_backend", config)
        self.assertIn("backend proxy_backend\n", config)
        self.assertIn("    balance roundrobin", config)
        self.assertIn("    server p1 192.0.2.10:8080 check", config)
        self.assertIn("    server p2 proxy.example:3128 check", config)
        self.assertNotIn("reject", config)
        self.assertLess(config.index("192.0.2.10"), config.index("proxy.example"))

    def test_ipv6_address_is_bracketed(self):
        config = convert(["http://[2001:db8::1]:65535"])
        self.assertIn("    server p1 [2001:db8::1]:65535 check", config)

    def test_bad_lines_and_non_http_schemes_are_skipped(self):
        config = convert([
            "", "not a proxy", "https://192.0.2.10:8080",
            "socks4://192.0.2.10:1080", "socks5h://192.0.2.10:1080",
            "http://192.0.2.10", "http://192.0.2.10:0",
            "http://192.0.2.10:65536", "http://192.0.2.10:nope",
            "http://:8080", "http://-proxy.example:8080", "http://.example:80",
            "http://999.2.3.4:80", "http://[2001:db8::1]oops:8080",
            "http://[fe80::1%25eth0]:8080", "http://[bogus]:80",
            "http://192.0.2.10:8080/path", "http://192.0.2.10:8080?query",
            "http://192.0.2.10:8080#fragment", "   http://192.0.2.20:3128/  ",
        ])
        self.assertEqual(config.count("    server "), 1)
        self.assertIn("    server p1 192.0.2.20:3128 check", config)

    def test_unspecified_addresses_never_become_servers(self):
        config = convert([
            "http://0.0.0.0:8080", "http://[::]:8080",
            "http://[::ffff:0.0.0.0]:8080", "http://0:8080",
            "http://0.0:8080",
        ])
        self.assertEqual(config, convert([]))

    def test_credentials_even_empty_userinfo_are_not_supported(self):
        config = convert([
            "http://user:pass@192.0.2.10:8080",
            "http://user@192.0.2.10:8080",
            "http://:pass@192.0.2.10:8080",
            "http://@192.0.2.10:8080",
            "http://:@192.0.2.10:8080",
        ])
        self.assertEqual(config, convert([]))

    def test_empty_backend_refuses_connections(self):
        for lines in ([], ["", "bad line", "socks5://192.0.2.10:1080"]):
            with self.subTest(lines=lines):
                config = convert(lines)
                self.assertIn("    bind 127.0.0.1:3128", config)
                self.assertIn("    default_backend proxy_backend", config)
                self.assertIn("backend proxy_backend\n", config)
                self.assertIn("    tcp-request content reject", config)
                self.assertNotIn("    server ", config)

    def test_a_line_cannot_rewrite_the_config(self):
        config = convert([
            "http://evil.example:80\nfrontend stolen\n    bind *:3128",
            "http://evil.example%0anew:80", "http://evil.example;bind:80",
            "http://evil.example$VAR:80", "http://evil.example\\name:80",
            "http://evil.example\tname:80", "http://evil.example:80#comment",
            "http://192.0.2.10:8080",
        ])
        self.assertNotIn("evil.example", config)
        self.assertNotIn("stolen", config)
        self.assertEqual(config.count("    bind "), 1)
        self.assertEqual(config.count("    server "), 1)

    def test_cli_prints_config_or_empty_reject_backend(self):
        script = Path(__file__).resolve().parents[2] / "examples/converters/haproxy.py"
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "proxies.txt"
            for lines in ([], ["http://192.0.2.10:8080", "bad line"]):
                with self.subTest(lines=lines):
                    source.write_text("\n".join(lines), encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, str(script), str(source)],
                        capture_output=True, text=True, check=True,
                    )
                    self.assertEqual(result.stdout, convert(lines) + "\n")
                    self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
