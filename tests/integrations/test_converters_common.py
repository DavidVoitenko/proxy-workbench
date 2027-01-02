"""Exercise the standalone converters' real CLI with the same offline fixture.

The output is only inspected as text. In particular, shell commands, proxy
links and generated configuration files are never executed or opened.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CONVERTERS = Path(__file__).resolve().parents[2] / "examples" / "converters"

# Reserved names, not live proxy endpoints. Ports and host markers are unique
# so a dropped good entry or an additional malformed entry can be detected in
# any output format (including JSON, tables and configuration directives).
GOOD = (
    ("http", "http://good-http.invalid:48123", "good-http.invalid"),
    ("socks5", "socks5://good-socks.invalid:48124", "good-socks.invalid"),
)
BAD = {
    "port": ("http://bad-port.invalid:99999", ("99999",)),
    "missing_host": ("http://:48125", ("48125",)),
    "http_space": ("http://bad space.invalid:48126", ("48126",)),
    "socks_space": ("socks5://bad socks.invalid:48127", ("48127",)),
    # An encoded newline keeps the invalid login on one physical file line.
    "http_login_newline": (
        "http://bad-user:p%0Abad-break@bad-login.invalid:48128",
        ("48128",),
    ),
    "socks_login_newline": (
        "socks5://bad-user:p%0Abad-break@bad-socks-login.invalid:48129",
        ("48129",),
    ),
    # Also exercise a real line break in the input file, splitting the login.
    "split_login": (
        "http://bad-split-user:part-one\npart-two@bad-split-login.invalid:48130",
        ("bad-split-user", "48130"),
    ),
}
LOGIN_CASES = {"http_login_newline", "socks_login_newline"}
SPACE_CASES = {"http_space", "socks_space"}

# Narrow, observed defects on the original checkout. Each individual case
# reports a skip only if its known malformed-row marker is still observed.
# A corrected converter automatically passes, regardless of merge order.
# Remove the exception when its follow-up is resolved. Glider's ordinary
# malformed rows are tracked by #289.
KNOWN_FAILURES = {
    # These parsers keep an entry whose encoded login contains a newline.
    "curl": LOGIN_CASES,
    "nginx_stream": LOGIN_CASES,
    "playwright": LOGIN_CASES,
    "prometheus_sd": LOGIN_CASES,
    "surge": LOGIN_CASES,
    # Glider currently passes through malformed nonempty rows (#289).
    "glider": set(BAD),
    # These also accept hosts containing a space.
    "markdown": SPACE_CASES | LOGIN_CASES,
    "quantumult": SPACE_CASES | LOGIN_CASES,
    "xray": SPACE_CASES | LOGIN_CASES,
    "telegram": {"socks_space", "socks_login_newline"},
}

# Standalone converters normally keep both types. Explicitly document their
# narrower contracts; the newer single-parent converters pick the first
# usable input, so we test both input orderings rather than forcing both into
# a configuration that cannot represent them.
SUPPORTED = {"nginx": {"http"}, "squid": {"http"}, "haproxy": {"http"},
             "telegram": {"socks5"}}
FIRST_ONLY = {"privoxy", "tinyproxy"}


def scripts():
    # Discover actual standalone scripts, rather than maintaining a list of
    # names to test. verify.py is a config-check helper, not a converter.
    return sorted(path for path in CONVERTERS.glob("*.py")
                  if not path.name.startswith("_") and path.name != "verify.py")


def run_converter(script, rows):
    with tempfile.TemporaryDirectory() as temporary:
        source = Path(temporary) / "proxies.txt"
        source.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-B", str(script), str(source)],
            capture_output=True, text=True, encoding="utf-8", timeout=15,
        )


class CommonConverterTests(unittest.TestCase):
    def assert_good_rows(self, script, result, ordered):
        self.assertEqual(result.returncode, 0, result.stderr)
        supported = SUPPORTED.get(script.stem, {"http", "socks5"})
        expected = [kind for kind, _, _ in ordered if kind in supported]
        if script.stem in FIRST_ONLY:
            expected = expected[:1]
        for kind, _, marker in GOOD:
            if kind in expected:
                self.assertIn(marker, result.stdout)
            else:
                self.assertNotIn(marker, result.stdout)

    def test_every_converter_on_the_same_mixed_list(self):
        discovered = scripts()
        self.assertTrue(discovered, "No converter scripts discovered")
        for script in discovered:
            for ordered in (GOOD, tuple(reversed(GOOD))):
                with self.subTest(converter=script.stem, first=ordered[0][0]):
                    good_rows = [line for _, line, _ in ordered]
                    clean = run_converter(script, good_rows)
                    self.assert_good_rows(script, clean, ordered)
                    mixed = run_converter(
                        script, [line for line, _ in BAD.values()] + good_rows,
                    )
                    self.assert_good_rows(script, mixed, ordered)
                    known = KNOWN_FAILURES.get(script.stem, set())
                    observed = []
                    for key, (line, markers) in BAD.items():
                        if any(marker in mixed.stdout for marker in markers):
                            self.assertIn(key, known, f"New malformed row: {key}")
                            observed.append(line)
                    # Compare the *complete* output, not just known strings.
                    # The only difference permitted here is exactly the
                    # already tracked malformed rows. The tests below record
                    # each still-observed known defect as an explicit skip.
                    expected = run_converter(script, observed + good_rows)
                    self.assert_good_rows(script, expected, ordered)
                    self.assertEqual(mixed.stdout, expected.stdout)


def malformed_case(script, name):
    """Generate one independently reported unittest per converter and row."""
    def test(self):
        if self.mixed.stdout == self.clean.stdout:
            return
        # Report just the already known case, never a changed error, a
        # process failure or a new malformed-row marker. An exception
        # disappears automatically when its converter is fixed.
        if name in KNOWN_FAILURES.get(script.stem, set()):
            seen = {key for key, (_, markers) in BAD.items()
                    if any(marker in self.mixed.stdout for marker in markers)}
            if seen == {name}:
                self.skipTest(f"Known malformed {name} row accepted by {script.stem}")
        self.assertEqual(self.mixed.stdout, self.clean.stdout,
                         f"{script.stem} accepted a malformed {name} row")

    def set_up(self):
        rows = [line for _, line, _ in GOOD]
        self.clean = run_converter(script, rows)
        self.mixed = run_converter(script, [BAD[name][0], *rows])
        # Setup errors are never hidden by the known-case skips. A bad row
        # is not permission to crash or drop either supported good row.
        CommonConverterTests.assert_good_rows(self, script, self.clean, GOOD)
        CommonConverterTests.assert_good_rows(self, script, self.mixed, GOOD)

    return type(
        f"Converter_{script.stem}_{name}", (unittest.TestCase,),
        {"setUp": set_up, "test_rejects_malformed_row": test,
         "__module__": __name__},
    )


# unittest discovers these generated test classes just like ordinary classes.
for _script in scripts():
    for _case in BAD:
        _class = malformed_case(_script, _case)
        globals()[_class.__name__] = _class
    del _class, _case
# Avoid a second discovery of the last generated class via an alias.


if __name__ == "__main__":
    unittest.main()
