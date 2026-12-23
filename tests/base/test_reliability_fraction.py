"""reliability_fraction keeps a measured zero and rejects invalid ratios.

Zero is a real measurement (every probe failed), while a missing or
invalid value is None, so callers can tell "measured as dead" apart from
"not measured".
"""
import math
import unittest

from proxy_workbench.base.admission import reliability_fraction


class ReliabilityFraction(unittest.TestCase):
    def test_measured_values_are_kept(self):
        cases = [
            (0, 0.0),
            (1, 1.0),
            (0.5, 0.5),
            ('0.5', 0.5),
            ('0', 0.0),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(reliability_fraction(value), expected)

    def test_zero_is_a_measurement_not_a_missing_value(self):
        self.assertIsNotNone(reliability_fraction(0))

    def test_invalid_values_are_none(self):
        cases = [
            None,
            True,
            False,
            -0.1,
            1.1,
            'text',
            '',
            math.nan,
            math.inf,
            -math.inf,
        ]
        for value in cases:
            with self.subTest(value=value):
                self.assertIsNone(reliability_fraction(value))


if __name__ == '__main__':
    unittest.main()
