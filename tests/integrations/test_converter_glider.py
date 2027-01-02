
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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

    def test_broken_lines(self):
        lines = [
            "bad line",
            "http://192.0.2.10:notaport",
            "http://192.0.2.10:99999",
            "http://192.0.2.10:0",
            "http://192.0.2.10",
            "http://:8080",
            "http://[broken:8080",
            "http://[2001:db8::1]junk:8080",
            "http://192.0.2.10:8080/path",
            "https://192.0.2.10:8080",
            "socks5h://192.0.2.20:1080",
            "direct://",
            "http://192.0.2.10:8080#priority=10",
            "http://192.0.2.10:8080?pretend=true",
            "http://192.0.2.10:8080,anything",
            "http://user,other:pass@192.0.2.10:8080",
            "http://bad\\host:8080",
            "http://bad host:8080",
            "http://proxy.example..:8080",
            "http://999.999.999.999:8080",
            "http://user:p%xx@192.0.2.10:8080",
            "http://192.0.2.10:8080\nstrategy=ha",
            "socks5://[2001:db8::1]:1080",
            "http://user:p%40ss@proxy.example:8080",
        ]
        self.assertEqual(
            convert(lines),
            "listen=127.0.0.1:3128\n"
            "strategy=rr\n"
            "forward=socks5://[2001:db8::1]:1080\n"
            "forward=http://user:p%40ss@proxy.example:8080",
        )

    def test_native_socks4a_scheme(self):
        self.assertIn("forward=socks4a://proxy.example:1080", convert([
            "socks4a://proxy.example:1080",
        ]))

    def run_converter(self, contents):
        script = Path(__file__).resolve().parents[2] / "examples/converters/glider.py"
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "proxies.txt"
            source.write_text(contents, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(script), str(source)],
                capture_output=True, text=True, check=False,
            )

    def test_empty_file(self):
        result = self.run_converter("")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("no usable proxy", result.stderr.lower())
        with self.assertRaises(ValueError):
            convert([])

    def test_only_broken_lines(self):
        result = self.run_converter("not a proxy\nhttp://192.0.2.10:99999\ndirect://\n")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("no usable proxy", result.stderr.lower())

    def test_cli_valid_lines(self):
        result = self.run_converter("bad line\nhttp://192.0.2.10:8080\n")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.stdout,
                         "listen=127.0.0.1:3128\nstrategy=rr\n"
                         "forward=http://192.0.2.10:8080\n")


if __name__ == "__main__":
    unittest.main()
