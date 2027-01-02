
import unittest

from examples.converters.glider import convert


class TestGliderConverter(unittest.TestCase):

    def test_example(self):
        lines = [
            "http://192.0.2.10:8080",
            "socks5://192.0.2.20:1080",
            "socks4://192.0.2.30:4145",
        ]

        expected = (
            "listen=127.0.0.1:3128\n"
            "strategy=rr\n"
            "forward=http://192.0.2.10:8080\n"
            "forward=socks5://192.0.2.20:1080\n"
            "forward=socks4://192.0.2.30:4145"
        )

        self.assertEqual(convert(lines), expected)

    def test_blank_lines(self):
        lines = [
            "http://192.0.2.10:8080",
            "",
            "   ",
            "socks5://192.0.2.20:1080",
        ]

        expected = (
            "listen=127.0.0.1:3128\n"
            "strategy=rr\n"
            "forward=http://192.0.2.10:8080\n"
            "forward=socks5://192.0.2.20:1080"
        )

        self.assertEqual(convert(lines), expected)

    def test_empty_file(self):
        self.assertEqual(
            convert([]),
            "listen=127.0.0.1:3128\nstrategy=rr"
        )

    def test_skips_comments_of_our_lists(self):
        self.assertEqual(
            convert(["# signed 1", "http://192.0.2.10:8080"]),
            "listen=127.0.0.1:3128\nstrategy=rr\nforward=http://192.0.2.10:8080",
        )


if __name__ == "__main__":
    unittest.main()
