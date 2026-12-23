"""Unit tests for examples/converters/quantumult.py."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_SCRIPT = (
    Path(__file__).resolve().parents[2] / "examples" / "converters" / "quantumult.py"
)
_SPEC = importlib.util.spec_from_file_location("quantumult_converter", _SCRIPT)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError(f"Unable to load {_SCRIPT}")
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
convert = _MODULE.convert


class QuantumultConverterTests(unittest.TestCase):
    def test_converts_example_and_skips_socks4(self) -> None:
        lines = [
            "http://192.0.2.10:8080",
            "socks5://192.0.2.20:1080",
            "socks4://192.0.2.30:4145",
        ]
        expected = (
            "[server_local]\n"
            "http=192.0.2.10:8080, fast-open=false, udp-relay=false, tag=p1\n"
            "socks5=192.0.2.20:1080, fast-open=false, udp-relay=false, tag=p2\n"
        )
        self.assertEqual(convert(lines), expected)

    def test_skips_blank_lines(self) -> None:
        lines = [
            "",
            "   ",
            "http://192.0.2.10:8080\n",
            "\t\n",
            "socks5://192.0.2.20:1080",
            "",
        ]
        expected = (
            "[server_local]\n"
            "http=192.0.2.10:8080, fast-open=false, udp-relay=false, tag=p1\n"
            "socks5=192.0.2.20:1080, fast-open=false, udp-relay=false, tag=p2\n"
        )
        self.assertEqual(convert(lines), expected)

    def test_empty_input_returns_header_only(self) -> None:
        self.assertEqual(convert([]), "[server_local]\n")

    def test_handles_uppercase_scheme_ipv6_and_invalid_entries(self) -> None:
        lines = [
            "HTTP://[2001:db8::1]:8080",
            "http://192.0.2.10",
            "http://192.0.2.10:notaport",
            "ftp://192.0.2.10:21",
        ]
        expected = (
            "[server_local]\n"
            "http=[2001:db8::1]:8080, fast-open=false, udp-relay=false, tag=p1\n"
        )
        self.assertEqual(convert(lines), expected)

    def test_cli_reads_file_and_prints_result(self) -> None:
        sample = (
            "http://192.0.2.10:8080\n"
            "socks5://192.0.2.20:1080\n"
            "socks4://192.0.2.30:4145\n"
        )
        expected = (
            "[server_local]\n"
            "http=192.0.2.10:8080, fast-open=false, udp-relay=false, tag=p1\n"
            "socks5=192.0.2.20:1080, fast-open=false, udp-relay=false, tag=p2\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            proxies = Path(tmp) / "proxies.txt"
            proxies.write_text(sample, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(_SCRIPT), str(proxies)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, expected)

    def test_cli_without_argument_exits_with_usage_error(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(_SCRIPT)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Usage:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
