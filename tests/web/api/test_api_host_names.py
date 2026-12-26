"""Tests for the Host header helpers of the control API."""

import unittest

from proxy_workbench.web.api.v1_http import host_header_name, is_loopback_host


class ApiHostNamesTest(unittest.TestCase):
    def test_host_header_name(self):
        cases = [
            ("localhost", "localhost"),
            ("localhost:8765", "localhost"),
            ("LOCALHOST:8765", "localhost"),
            ("  LocalHost:8765  ", "localhost"),
            ("127.0.0.1", "127.0.0.1"),
            ("127.0.0.1:8765", "127.0.0.1"),
            ("[::1]:8765", "::1"),
            ("[::1]", "::1"),
            ("::1", "::1"),
            ("[::1", ""),
            ("::1]", ""),
            ("example.org:8765", "example.org"),
            ("127.0.0.1.example.org", "127.0.0.1.example.org"),
            ("127.0.0.1.example.org:8765", "127.0.0.1.example.org"),
            ("", ""),
            (None, ""),
        ]
        for host, expected in cases:
            with self.subTest(host=host):
                self.assertEqual(host_header_name(host), expected)

    def test_is_loopback_host(self):
        cases = [
            ("localhost", True),
            ("localhost:8765", True),
            ("LOCALHOST:8765", True),
            ("  LocalHost:8765  ", True),
            ("127.0.0.1", True),
            ("127.0.0.1:8765", True),
            ("[::1]:8765", True),
            ("[::1]", True),
            ("::1", True),
            ("[::1", False),
            ("::1]", False),
            ("example.org", False),
            ("example.org:8765", False),
            ("127.0.0.1.example.org", False),
            ("127.0.0.1.example.org:8765", False),
            ("localhost.example.org", False),
            ("127.0.0.2", False),
            ("[::2]:8765", False),
            ("", False),
            (None, False),
        ]
        for host, expected in cases:
            with self.subTest(host=host):
                self.assertIs(is_loopback_host(host), expected)


if __name__ == "__main__":
    unittest.main()
