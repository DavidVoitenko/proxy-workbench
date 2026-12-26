import json
import unittest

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


if __name__ == "__main__":
    unittest.main()
