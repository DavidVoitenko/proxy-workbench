"""Whole base/secrets.py suite in one command: `.venv/bin/python -m unittest tests.project.test_secrets`.

Every case lives in its own file so that a single area can be run on its own
(`.venv/bin/python -m unittest tests.base.test_secrets_access`, and so on).
"""
from fnmatch import fnmatchcase
import sys
import unittest
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tests.base import (
    test_secrets_access, test_secrets_endpoint, test_secrets_policy, test_secrets_redaction, test_secrets_vault,
    test_secrets_verifier,
)

MODULES = (test_secrets_verifier, test_secrets_vault, test_secrets_access,
           test_secrets_endpoint, test_secrets_policy, test_secrets_redaction)


def load_tests(loader, tests, pattern):
    # Discovery already includes any matching sibling modules. Keep the
    # aggregate for explicit invocation and for narrower discovery patterns.
    suite = unittest.TestSuite(tests)
    for module in MODULES:
        if pattern and fnmatchcase(Path(module.__file__).name, pattern):
            continue
        suite.addTests(loader.loadTestsFromModule(module))
    return suite


if __name__ == '__main__':
    unittest.main()
