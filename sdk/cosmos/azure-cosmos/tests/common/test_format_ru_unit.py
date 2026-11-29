# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for format_ru_charge, which turns a numeric request charge into the string
stored in the x-ms-request-charge response header.

The request charge is the number of request units (RUs) an operation used. The exact
string matters because callers may compare header values as text, and "1.0" and "1"
are different strings.
"""
import unittest

from azure.cosmos._helpers._wire_encoding import format_ru_charge


class TestFormatRuCharge(unittest.TestCase):
    """Exact string output for each kind of request charge. The helper uses Python's
    normal float-to-text form, str(float(value)).
    """

    def test_whole_ru_renders_with_decimal_zero_rust(self):
        """A whole number keeps its decimal point: 1.0 becomes "1.0", not "1"."""
        self.assertEqual(format_ru_charge(1.0), "1.0")

    def test_two_digit_decimal_renders_as_typed_rust(self):
        """A value with two decimals is kept as typed, with no rounding."""
        self.assertEqual(format_ru_charge(1.43), "1.43")

    def test_trailing_zero_after_decimal_is_dropped_rust(self):
        """1.50 becomes "1.5", the normal Python form, not a fixed number of decimals.
        """
        self.assertEqual(format_ru_charge(1.50), "1.5")

    def test_zero_renders_as_zero_point_zero_rust(self):
        """0.0 becomes "0.0", not "0"."""
        self.assertEqual(format_ru_charge(0.0), "0.0")

    def test_int_input_is_coerced_to_float_rust(self):
        """An integer is turned into a float first, so 2 becomes "2.0", not "2"."""
        self.assertEqual(format_ru_charge(2), "2.0")  # type: ignore[arg-type]

    def test_large_charge_does_not_use_scientific_notation_rust(self):
        """Large charges are not written in scientific notation, so 123456.78 stays
        "123456.78".
        """
        self.assertEqual(format_ru_charge(123456.78), "123456.78")

    def test_negative_value_passes_through_rust(self):
        """A negative value is formatted, not rejected."""
        self.assertEqual(format_ru_charge(-1.5), "-1.5")

    def test_typical_charges_render_as_expected_rust(self):
        """Typical charges for reads, queries and writes render as expected. Whole
        numbers such as 1.0 and 5.0 keep ".0".
        """
        golden = {
            1.0: "1.0",       # typical point read
            2.27: "2.27",     # small single-partition query
            3.71: "3.71",     # heavier read
            5.0: "5.0",       # whole-number write charge -> "5.0", not "5"
            10.29: "10.29",   # larger write
        }
        for charge, expected in golden.items():
            self.assertEqual(
                format_ru_charge(charge),
                expected,
                msg="charge {!r} must render as {!r}".format(charge, expected),
            )


if __name__ == "__main__":
    unittest.main()
