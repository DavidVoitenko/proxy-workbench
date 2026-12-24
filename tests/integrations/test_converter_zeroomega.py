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


if __name__ == "__main__":
    unittest.main()
