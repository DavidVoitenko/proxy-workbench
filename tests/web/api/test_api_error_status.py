"""default_status lets the error code decide the HTTP status.

Every documented code must map to a real error status, a code listed in
CODE_STATUS wins over its group, and an unknown code still gets a valid
status instead of crashing the error path.
"""
import unittest

from proxy_workbench.web.api.v1_errors import (
    CODE_STATUS,
    ERROR_DOMAIN_STATUS,
    MESSAGES,
    default_status,
)


class ApiErrorStatus(unittest.TestCase):
    def test_every_documented_code_has_an_error_status(self):
        for code in MESSAGES:
            with self.subTest(code=code):
                status = default_status(code)
                self.assertGreaterEqual(status, 400)
                self.assertLessEqual(status, 599)

    def test_listed_code_wins_over_its_group(self):
        for code, status in CODE_STATUS.items():
            with self.subTest(code=code):
                self.assertEqual(default_status(code), status)
        # Spot-check the overrides that differ from their group status.
        self.assertNotEqual(
            CODE_STATUS['E_VALIDATION_METHOD'], ERROR_DOMAIN_STATUS['VALIDATION'])
        self.assertEqual(default_status('E_VALIDATION_METHOD'), 405)
        self.assertEqual(default_status('E_AUTH_ORIGIN'), 403)
        self.assertEqual(default_status('E_LIMIT_QUEUE'), 429)
        self.assertEqual(default_status('E_STATE_NOT_FOUND'), 404)

    def test_group_status_applies_without_an_override(self):
        cases = [
            ('E_AUTH_MISSING', 401),
            ('E_VALIDATION_FIELD', 400),
            ('E_LIMIT_BODY', 413),
            ('E_CONFLICT_BUSY', 409),
        ]
        for code, expected in cases:
            with self.subTest(code=code):
                self.assertNotIn(code, CODE_STATUS)
                self.assertEqual(default_status(code), expected)

    def test_unknown_code_still_gets_a_valid_status(self):
        for code in ('E_WHATEVER_NEW', 'E_X', ''):
            with self.subTest(code=code):
                status = default_status(code)
                self.assertGreaterEqual(status, 400)
                self.assertLessEqual(status, 599)


if __name__ == '__main__':
    unittest.main()
