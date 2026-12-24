import unittest

from examples.converters.telegram import convert


class TestTelegramConverter(unittest.TestCase):

    def test_example(self):
        lines = [
            "http://192.0.2.10:8080",
            "socks5://192.0.2.20:1080",
            "socks4://192.0.2.30:4145",
        ]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080",
        )

    def test_blank_lines(self):
        lines = [
            "",
            "   ",
            "socks5://192.0.2.20:1080",
            "",
        ]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080",
        )

    def test_empty_file(self):
        self.assertEqual(convert([]), "")

    def test_credentials_are_kept(self):
        lines = ["socks5://alice:secret@192.0.2.20:1080"]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080"
            "&user=alice&pass=secret",
        )

    def test_encoded_credentials_are_not_double_encoded(self):
        lines = ["socks5://al%40ice:p%2Fw@192.0.2.20:1080"]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080"
            "&user=al%40ice&pass=p%2Fw",
        )

    def test_broken_line_is_skipped(self):
        lines = [
            "socks5://[bad:1080",
            "socks5://192.0.2.20:1080",
        ]

        self.assertEqual(
            convert(lines),
            "https://t.me/socks?server=192.0.2.20&port=1080",
        )


if __name__ == "__main__":
    unittest.main()
