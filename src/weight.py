# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""Unit conversion, display formatting, and billable round-up. Pure: no GTK."""
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from .scale.protocol import unit_label

DASH = "—"

OZ, LB, KG, G = 11, 12, 3, 2

# Exact grams per unit for every convertible unit code; others pass through.
GRAMS_PER_UNIT = {
    1: Decimal("0.001"),  # mg
    2: Decimal("1"),  # g
    3: Decimal("1000"),  # kg
    4: Decimal("0.2"),  # carat
    6: Decimal("0.06479891"),  # grain
    7: Decimal("1.55517384"),  # pennyweight
    8: Decimal("1000000"),  # tonne
    9: Decimal("907184.74"),  # short ton
    10: Decimal("31.1034768"),  # troy ounce
    11: Decimal("28.349523125"),  # ounce
    12: Decimal("453.59237"),  # pound
}

DISPLAY_UNITS = ("lb-oz", "oz", "lb", "kg", "g")
ROUNDING_CHOICES = ("off", "ounce", "pound", "100g", "kilogram")

_DISPLAY_BASE = {"lb-oz": OZ, "oz": OZ, "lb": LB, "kg": KG, "g": G}
_DEFAULT_DECIMALS = {OZ: 1, LB: 2, KG: 3, G: 0}
_SYMBOL = {OZ: "oz", LB: "lb", KG: "kg", G: "g"}
_INCREMENTS = {
    "ounce": (OZ, Decimal(1)),
    "pound": (LB, Decimal(1)),
    "100g": (G, Decimal(100)),
    "kilogram": (KG, Decimal(1)),
}


def is_convertible(unit_code):
    return unit_code in GRAMS_PER_UNIT


def convert(value, from_code, to_code):
    if from_code == to_code:
        return value
    return value * GRAMS_PER_UNIT[from_code] / GRAMS_PER_UNIT[to_code]


def native_decimals(value):
    exponent = value.as_tuple().exponent
    return max(0, -exponent) if isinstance(exponent, int) else 0


def display_decimals(value, unit_code, display_unit):
    base = _DISPLAY_BASE[display_unit]
    if unit_code == base:
        return native_decimals(value)
    return _DEFAULT_DECIMALS[base]


def _quantize(value, decimals):
    return value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def _ceil(value, decimals):
    # Quantize away conversion noise first so exact conversions aren't bumped up.
    return value.quantize(Decimal("1e-9")).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_CEILING)


def _number(value, decimals, trim=False):
    text = f"{_quantize(value, decimals):.{decimals}f}"
    if trim and "." in text:
        # Billable amounts are exact multiples of the increment: drop ".0", "1.100" -> "1.1".
        text = text.rstrip("0").rstrip(".")
    return text


def _lb_oz(total_oz, decimals, trim):
    # Round first, then split, so 15.96 oz becomes "1 lb 0.0 oz", not "16.0 oz".
    pounds, ounces = divmod(_quantize(total_oz, decimals), 16)
    oz_text = f"{_number(ounces, decimals, trim)} oz"
    if pounds == 0:
        return oz_text
    return f"{pounds:.0f} lb {oz_text}"


def format_weight(value, unit_code, display_unit):
    """The live/exact weight with a fixed number of decimals."""
    if not is_convertible(unit_code):
        return f"{_number(value, native_decimals(value))} {unit_label(unit_code)}"
    base = _DISPLAY_BASE[display_unit]
    decimals = display_decimals(value, unit_code, display_unit)
    converted = convert(value, unit_code, base)
    if display_unit == "lb-oz":
        return _lb_oz(converted, decimals, trim=False)
    return f"{_number(converted, decimals)} {_SYMBOL[base]}"


def billable(value, unit_code, rounding):
    """(amount, unit_code) rounded up to the increment, or None when hidden."""
    if rounding == "off" or not is_convertible(unit_code):
        return None
    inc_code, step = _INCREMENTS[rounding]
    exact = convert(value, unit_code, inc_code).quantize(Decimal("1e-9"))
    return (exact / step).to_integral_value(rounding=ROUND_CEILING) * step, inc_code


def format_billable(value, unit_code, display_unit, rounding):
    result = billable(value, unit_code, rounding)
    if result is None:
        return None
    amount, inc_code = result
    if amount == 0:
        return DASH
    base = _DISPLAY_BASE[display_unit]
    converted = _ceil(convert(amount, inc_code, base), _DEFAULT_DECIMALS[base])
    if display_unit == "lb-oz":
        return _lb_oz(converted, _DEFAULT_DECIMALS[OZ], trim=True)
    return f"{_number(converted, _DEFAULT_DECIMALS[base], trim=True)} {_SYMBOL[base]}"


def numeric_weight(value, unit_code, display_unit):
    """(number, unit label) for copying and CSV. lb + oz is expressed in ounces."""
    if not is_convertible(unit_code):
        return _number(value, native_decimals(value)), unit_label(unit_code)
    base = _DISPLAY_BASE[display_unit]
    decimals = display_decimals(value, unit_code, display_unit)
    return _number(convert(value, unit_code, base), decimals), _SYMBOL[base]


def numeric_billable(value, unit_code, display_unit, rounding):
    result = billable(value, unit_code, rounding)
    if result is None:
        return ""
    amount, inc_code = result
    base = _DISPLAY_BASE[display_unit]
    decimals = _DEFAULT_DECIMALS[base]
    return _number(_ceil(convert(amount, inc_code, base), decimals), decimals, trim=True)


def copy_weight_text(value, unit_code, display_unit):
    if display_unit == "lb-oz" and is_convertible(unit_code):
        return format_weight(value, unit_code, display_unit)
    return numeric_weight(value, unit_code, display_unit)[0]


def copy_billable_text(value, unit_code, display_unit, rounding):
    text = format_billable(value, unit_code, display_unit, rounding)
    if text is None or text == DASH:
        return None
    if display_unit == "lb-oz":
        return text
    return numeric_billable(value, unit_code, display_unit, rounding)
