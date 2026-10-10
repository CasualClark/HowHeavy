# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

from decimal import Decimal

import pytest

from how_heavy import weight
from how_heavy.weight import (
    DASH, billable, copy_billable_text, copy_weight_text, format_billable,
    format_weight, numeric_billable, numeric_weight,
)

OZ, LB, KG, G = 11, 12, 3, 2
D = Decimal


@pytest.mark.parametrize("value, unit, display, expected", [
    (D("35.4"), OZ, "lb-oz", "2 lb 3.4 oz"),
    (D("9.8"), OZ, "lb-oz", "9.8 oz"),  # pound part left out under 1 lb
    (D("32.0"), OZ, "lb-oz", "2 lb 0.0 oz"),
    (D("9.8"), OZ, "oz", "9.8 oz"),
    (D("35.4"), OZ, "lb", "2.21 lb"),  # 2.2125 lb, 2 dp, half up
    (D("35.4"), OZ, "kg", "1.004 kg"),  # 1003.573 g
    (D("35.4"), OZ, "g", "1004 g"),
    (D("250"), G, "g", "250 g"),  # native unit keeps native precision
    (D("1.25"), KG, "kg", "1.25 kg"),
    (D("1.25"), KG, "g", "1250 g"),
    (D("2.50"), LB, "lb", "2.50 lb"),
    (D("2.5"), LB, "lb-oz", "2 lb 8.0 oz"),
    (D("0.0"), OZ, "lb-oz", "0.0 oz"),
    (D("1000"), G, "kg", "1.000 kg"),
])
def test_format_weight(value, unit, display, expected):
    assert format_weight(value, unit, display) == expected


def test_lb_oz_rounds_before_splitting_so_it_carries():
    assert format_weight(D("0.998"), LB, "lb-oz") == "1 lb 0.0 oz"  # 15.968 oz
    assert format_weight(D("453.5"), G, "lb-oz") == "1 lb 0.0 oz"  # 15.9967 oz


def test_native_oz_precision_is_kept_in_lb_oz_mode():
    assert format_weight(D("15.96"), OZ, "lb-oz") == "15.96 oz"


@pytest.mark.parametrize("unit, label", [(0, "units"), (5, "taels"), (13, "units")])
def test_non_convertible_units_pass_through(unit, label):
    assert format_weight(D("12.5"), unit, "kg") == f"12.5 {label}"
    assert billable(D("12.5"), unit, "ounce") is None
    assert numeric_weight(D("12.5"), unit, "kg") == ("12.5", label)


@pytest.mark.parametrize("code, grams", [
    (1, "0.001"), (2, "1"), (3, "1000"), (4, "0.2"), (6, "0.06479891"),
    (7, "1.55517384"), (8, "1000000"), (9, "907184.74"), (10, "31.1034768"),
    (11, "28.349523125"), (12, "453.59237"),
])
def test_every_convertible_unit_converts_to_grams(code, grams):
    assert weight.convert(D(1), code, G) == D(grams)


def test_pound_to_ounce_is_exact():
    assert weight.convert(D("2.5"), LB, OZ) == D("40")


@pytest.mark.parametrize("value, unit, rounding, expected", [
    (D("2.0"), OZ, "ounce", (D(2), OZ)),  # exact boundary stays
    (D("2.01"), OZ, "ounce", (D(3), OZ)),
    (D("35.4"), OZ, "ounce", (D(36), OZ)),
    (D("35.4"), OZ, "pound", (D(3), LB)),
    (D("32.0"), OZ, "pound", (D(2), LB)),
    (D("35.4"), OZ, "100g", (D(1100), G)),  # 1003.57 g
    (D("35.4"), OZ, "kilogram", (D(2), KG)),
    (D("500"), G, "100g", (D(500), G)),
    (D("0.0"), OZ, "ounce", (D(0), OZ)),
])
def test_billable_rounds_up_to_the_increment(value, unit, rounding, expected):
    assert billable(value, unit, rounding) == expected


def test_billable_off_is_none():
    assert billable(D("35.4"), OZ, "off") is None
    assert format_billable(D("35.4"), OZ, "lb-oz", "off") is None


def test_conversion_noise_does_not_round_up_an_exact_value():
    # 453.59237 g is exactly 16 oz; converting must not produce 16.0000...1 -> 17.
    assert billable(D("453.59237"), G, "ounce") == (D(16), OZ)


@pytest.mark.parametrize("value, unit, display, rounding, expected", [
    (D("35.4"), OZ, "lb-oz", "ounce", "2 lb 4 oz"),
    (D("9.8"), OZ, "lb-oz", "ounce", "10 oz"),
    (D("35.4"), OZ, "oz", "ounce", "36 oz"),
    (D("35.4"), OZ, "oz", "pound", "48 oz"),
    (D("35.4"), OZ, "lb", "pound", "3 lb"),
    (D("35.4"), OZ, "g", "100g", "1100 g"),
    (D("35.4"), OZ, "kg", "100g", "1.1 kg"),
    (D("35.4"), OZ, "kg", "kilogram", "2 kg"),
    (D("0.0"), OZ, "lb-oz", "ounce", DASH),
    # Shown in another unit family, billable rounds up, never below the increment.
    (D("3.52"), OZ, "oz", "100g", "3.6 oz"),
    (D("3.52"), OZ, "lb-oz", "100g", "3.6 oz"),
    (D("20"), G, "g", "ounce", "29 g"),
    (D("20"), G, "kg", "ounce", "0.029 kg"),
    (D("9.8"), OZ, "kg", "ounce", "0.284 kg"),
    (D("1.5"), LB, "lb", "kilogram", "2.21 lb"),
])
def test_format_billable(value, unit, display, rounding, expected):
    assert format_billable(value, unit, display, rounding) == expected


def test_copy_text_is_formatted_for_lb_oz_and_bare_number_otherwise():
    assert copy_weight_text(D("35.4"), OZ, "lb-oz") == "2 lb 3.4 oz"
    assert copy_weight_text(D("35.4"), OZ, "oz") == "35.4"
    assert copy_weight_text(D("35.4"), OZ, "kg") == "1.004"
    assert copy_billable_text(D("35.4"), OZ, "lb-oz", "ounce") == "2 lb 4 oz"
    assert copy_billable_text(D("35.4"), OZ, "oz", "ounce") == "36"
    assert copy_billable_text(D("35.4"), OZ, "oz", "off") is None
    assert copy_billable_text(D("0.0"), OZ, "oz", "ounce") is None


def test_numeric_values_for_csv():
    assert numeric_weight(D("35.4"), OZ, "lb-oz") == ("35.4", "oz")
    assert numeric_weight(D("35.4"), OZ, "lb") == ("2.21", "lb")
    assert numeric_billable(D("35.4"), OZ, "lb-oz", "ounce") == "36"
    assert numeric_billable(D("35.4"), OZ, "lb", "pound") == "3"
    assert numeric_billable(D("35.4"), OZ, "lb", "off") == ""


def test_numeric_billable_rounds_up_across_unit_families():
    assert numeric_billable(D("3.52"), OZ, "oz", "100g") == "3.6"
    assert numeric_billable(D("20"), G, "g", "ounce") == "29"
    assert numeric_billable(D("1.5"), LB, "lb", "kilogram") == "2.21"
