"""Run the tests that start the real engine, and ask a second time before one of them turns a check red.

    python packaging/core_tests.py [--part 0 --of 3]

These tests start programs, wait for connections and cut them off, on a machine that is shared with others. Now and
then one of them comes too late. So every test that fails runs once more, alone. When it passes then, it is only named
in a warning: somebody should look at it, because a rare failure can also be a rare mistake of the program. A test that
fails twice is a failure, and so are more than a few at once.

The engine lies in the folder PROXY_WORKBENCH_TEST_CORE_DATA, see .github/workflows/core-tests.yml.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MARK = 'PROXY_WORKBENCH_TEST_CORE_DATA'
#: More failures than this in one part are no accident.
FEW = 5
_FAILED = re.compile(r'^(?:FAIL|ERROR): (\w+) \(([\w.]+)\)', re.MULTILINE)


def modules(part=0, of=1, tests=ROOT / 'tests'):
    """The files that need the engine, spread evenly."""
    found = sorted(path for path in tests.rglob('test_*.py') if MARK in path.read_text(encoding='utf-8'))
    return ['.'.join(path.relative_to(tests.parent).with_suffix('').parts) for path in found][part::of]


def failed(output):
    """Names under which the failed tests can be started again, each once."""
    names = []
    for test, place in _FAILED.findall(output):
        # `setUpClass (package.module.Class)` and older Pythons name the class only.
        name = place if place.endswith('.' + test) or not test.startswith('test') else f'{place}.{test}'
        if name not in names:
            names.append(name)
    return names


def run(names):
    """(exit code, output) of one process, shown while it runs."""
    process = subprocess.Popen([sys.executable, '-m', 'unittest', *names], cwd=ROOT, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    lines = []
    for line in process.stdout:
        lines.append(line)
        print(line, end='', flush=True)
    return process.wait(), ''.join(lines)


def check(names, run=run):
    code, output = run(names)
    if code == 0:
        return 0
    again = failed(output)
    if not again or len(again) > FEW:
        print(f'::error title=Real engine::{len(again) or "no named"} failed tests, that is no accident')
        return 1
    bad = []
    for name in again:
        print(f'\nOnce more, alone: {name}', flush=True)
        if run([name])[0] == 0:
            print(f'::warning title=Unsteady test::{name} failed once and passed alone')
        else:
            bad.append(name)
            print(f'::error title=Real engine::{name} failed twice')
    return int(bool(bad))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--part', type=int, default=0)
    parser.add_argument('--of', type=int, default=1)
    args = parser.parse_args(argv)
    if not os.environ.get(MARK):
        parser.error(f'{MARK} is not set')
    if not 0 <= args.part < args.of:
        parser.error('--part counts from 0')
    return check(modules(args.part, args.of))


if __name__ == '__main__':
    raise SystemExit(main())
