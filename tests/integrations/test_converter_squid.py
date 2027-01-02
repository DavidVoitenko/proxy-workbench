import unittest

from examples.converters.squid import convert

HEADER = (
    "http_port 127.0.0.1:3128\n"
    "http_access allow localhost\n"
    "http_access deny all"
)


class SquidConverterTest(unittest.TestCase):
    def test_example(self):
        lines = [
            "http://192.0.2.10:8080",
            "socks5://192.0.2.20:1080",
            "socks4://192.0.2.30:4145",
        ]
        self.assertEqual(
            convert(lines),
            HEADER + "\n"
            "cache_peer 192.0.2.10 parent 8080 0 no-query "
            "round-robin name=p1\n"
            "never_direct allow all",
        )

    def test_blank_line(self):
        self.assertEqual(
            convert(["", "http://192.0.2.10:8080", "  "]),
            HEADER + "\n"
            "cache_peer 192.0.2.10 parent 8080 0 no-query "
            "round-robin name=p1\n"
            "never_direct allow all",
        )

    def test_empty_file(self):
        # An empty list must not make Squid fall back to direct connections.
        self.assertEqual(convert([]), HEADER + "\nnever_direct allow all")

    def test_no_usable_proxies(self):
        # The same protection is needed if every input line is skipped.
        self.assertEqual(
            convert(["", "socks5://192.0.2.20:1080", "http://invalid"]),
            HEADER + "\nnever_direct allow all",
        )

    def test_several_peers_are_numbered_in_order(self):
        result = convert(
            ["http://192.0.2.10:8080", "http://proxy.example:3128"]
        )
        self.assertIn(
            "cache_peer 192.0.2.10 parent 8080 0 no-query "
            "round-robin name=p1",
            result,
        )
        self.assertIn(
            "cache_peer proxy.example parent 3128 0 no-query "
            "round-robin name=p2",
            result,
        )

    def test_credentials_become_the_peer_login(self):
        result = convert(["http://user:p%40ss@192.0.2.10:8080"])
        self.assertIn("name=p1 login=user:p@ss", result)

    def test_malformed_and_unsupported_lines_are_skipped(self):
        lines = [
            "socks5://192.0.2.20:1080",
            "https://192.0.2.10:8080",
            "http://192.0.2.10:notaport",
            "http://192.0.2.10:99999",
            "http://192.0.2.10:0",
            "http://:8080",
            "http://192.0.2.10",
            "not a proxy",
            "http://192.0.2.10:8080",
        ]
        result = convert(lines)
        self.assertEqual(result.count("cache_peer "), 1)
        self.assertIn("cache_peer 192.0.2.10 parent 8080", result)

    def test_a_line_cannot_rewrite_the_config(self):
        # The list can come from a stranger: no line may smuggle in a
        # second config directive, through the host or the credentials.
        lines = [
            "http://192.0.2.10:8080\nhttp_access allow all",
            "http://evil.example%0ahttp_access%20allow%20all:8080",
            "http://user:p%0ahttp_access%20allow%20all@192.0.2.10:8080",
            "http://user:p%20ss@192.0.2.10:8080",
            "http://192.0.2.10:8080#http_access allow all",
            "http://us%3Aer:pass@192.0.2.10:8080",
            "http://:pass@192.0.2.10:8080",
            "http://192.0.2.10:8080",
        ]
        result = convert(lines)
        self.assertEqual(result.count("cache_peer "), 1)
        self.assertEqual(result.count("http_access allow"), 1)
        self.assertNotIn("allow all\nhttp_access", result)


if __name__ == "__main__":
    unittest.main()
