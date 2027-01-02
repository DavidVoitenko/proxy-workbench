import unittest

from examples.converters.curl import convert


class CurlConverterTest(unittest.TestCase):
    def test_example(self):
        lines = [
            "http://192.0.2.10:8080",
            "socks5://192.0.2.20:1080",
            "socks4://192.0.2.30:4145",
        ]
        self.assertEqual(
            convert(lines),
            "#!/bin/sh\n"
            "curl -s -o /dev/null -m 10 -w '%{http_code} http://192.0.2.10:8080\\n' -x http://192.0.2.10:8080 https://example.com/\n"
            "curl -s -o /dev/null -m 10 -w '%{http_code} socks5://192.0.2.20:1080\\n' -x socks5://192.0.2.20:1080 https://example.com/\n"
            "curl -s -o /dev/null -m 10 -w '%{http_code} socks4://192.0.2.30:4145\\n' -x socks4://192.0.2.30:4145 https://example.com/",
        )

    def test_https_proxy(self):
        self.assertEqual(
            convert(["https://192.0.2.10:8080"]),
            "#!/bin/sh\n"
            "curl -s -o /dev/null -m 10 -w '%{http_code} https://192.0.2.10:8080\\n' -x https://192.0.2.10:8080 https://example.com/",
        )

    def test_socks5h_proxy(self):
        self.assertEqual(
            convert(["socks5h://192.0.2.20:1080"]),
            "#!/bin/sh\n"
            "curl -s -o /dev/null -m 10 -w '%{http_code} socks5h://192.0.2.20:1080\\n' -x socks5h://192.0.2.20:1080 https://example.com/",
        )

    def test_blank_line(self):
        self.assertEqual(
            convert(["", "http://192.0.2.10:8080", "  "]),
            "#!/bin/sh\n"
            "curl -s -o /dev/null -m 10 -w '%{http_code} http://192.0.2.10:8080\\n' -x http://192.0.2.10:8080 https://example.com/",
        )

    def test_empty_file(self):
        self.assertEqual(convert([]), "#!/bin/sh")

    def test_malformed_and_unsupported_lines_are_skipped(self):
        lines = [
            "socks5://[bad:1080",
            "ftp://192.0.2.10:8080",
            "https://192.0.2.10:notaport",
            "socks5h://192.0.2.20:99999",
            "http://192.0.2.10:notaport",
            "http://192.0.2.10:99999",
            "http://:8080",
            "not a proxy",
            "socks5://192.0.2.20:1080",
        ]
        result = convert(lines)
        self.assertEqual(result.count("curl "), 1)
        self.assertIn("socks5://192.0.2.20:1080", result)

    def test_shell_metacharacters_cannot_break_out(self):
        lines = [
            "http://user:p%40ss@192.0.2.10:8080",
            "http://192.0.2.10:8080;echo hacked",
            "http://$(touch${IFS}/tmp/pwned):8080",
        ]
        result = convert(lines)
        self.assertIn("-x http://user:p%40ss@192.0.2.10:8080", result)
        self.assertNotIn("echo hacked", result)
        self.assertNotIn("touch", result)

    def test_percent_in_write_out_format_is_doubled(self):
        # curl reads % commands in the -w format; %output{name} would
        # write a file chosen by whoever wrote the proxy line.
        lines = ["http://%output{written.txt}hello:p@127.0.0.1:9"]
        result = convert(lines)
        self.assertIn("%%output{written.txt}", result)
        self.assertIn("-w '%{http_code} http://%%output{written.txt}", result)
        # The -x argument keeps the proxy exactly as given.
        self.assertIn("-x 'http://%output{written.txt}hello:p@127.0.0.1:9'", result)


if __name__ == "__main__":
    unittest.main()
