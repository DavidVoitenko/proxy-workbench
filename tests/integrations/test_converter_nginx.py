import unittest

from examples.converters.nginx import convert

EXAMPLE = (
    "stream {\n"
    "    upstream proxies {\n"
    "        server 192.0.2.10:8080;\n"
    "    }\n"
    "    server {\n"
    "        listen 127.0.0.1:3128;\n"
    "        proxy_pass proxies;\n"
    "    }\n"
    "}"
)


class NginxConverterTest(unittest.TestCase):
    def test_example(self):
        lines = [
            "http://192.0.2.10:8080",
            "socks5://192.0.2.20:1080",
            "socks4://192.0.2.30:4145",
        ]
        self.assertEqual(convert(lines), EXAMPLE)

    def test_blank_line(self):
        self.assertEqual(
            convert(["", "http://192.0.2.10:8080", "  "]), EXAMPLE
        )

    def test_empty_file(self):
        # An upstream with no servers is a config nginx refuses to
        # load, so an empty input gets an empty stream block instead.
        self.assertEqual(
            convert([]),
            "stream {\n    # No usable http proxies in the input.\n}",
        )

    def test_several_servers_keep_their_order(self):
        result = convert(
            ["http://192.0.2.10:8080", "http://proxy.example:3128"]
        )
        self.assertIn("        server 192.0.2.10:8080;\n", result)
        self.assertIn("        server proxy.example:3128;\n", result)
        self.assertLess(
            result.index("192.0.2.10"), result.index("proxy.example")
        )

    def test_ipv6_server_keeps_its_brackets(self):
        result = convert(["http://[2001:db8::1]:8080"])
        self.assertIn("        server [2001:db8::1]:8080;\n", result)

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
            # Credentials cannot be used by the stream module, so a
            # line carrying them is skipped rather than half-kept.
            "http://user:pass@192.0.2.10:8080",
            "http://[fe80::1%25eth0]:8080",
            "http://192.0.2.10:8080",
        ]
        result = convert(lines)
        self.assertEqual(result.count("        server "), 1)
        self.assertIn("        server 192.0.2.10:8080;\n", result)

    def test_a_line_cannot_rewrite_the_config(self):
        # The list can come from a stranger: no line may smuggle in a
        # second directive or close the block early.
        lines = [
            "http://192.0.2.10:8080\n} stream { server { listen 1; } }",
            "http://evil.example%0a}stream{:8080",
            "http://evil.example;listen:8080",
            "http://192.0.2.10:8080#} stream {",
            "http://192.0.2.10:8080/path",
            "http://192.0.2.10:8080",
        ]
        result = convert(lines)
        self.assertEqual(result.count("        server "), 1)
        self.assertEqual(result.count("stream {"), 1)
        self.assertEqual(result.count("listen "), 1)
        self.assertNotIn("evil.example", result)


if __name__ == "__main__":
    unittest.main()
