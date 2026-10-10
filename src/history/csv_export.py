# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""History rows to CSV text. Pure: no GTK."""
import csv
import io

from ..weight import numeric_billable, numeric_weight

HEADER = ("#", "note", "time", "weight", "unit", "billable_weight", "scale")


def to_csv(entries, display_unit, rounding):
    """`entries` need number, note, time, value, unit_code, and scale_name attributes."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)  # RFC 4180 quoting, \r\n line endings
    writer.writerow(HEADER)
    for entry in sorted(entries, key=lambda e: e.number):
        number, unit = numeric_weight(entry.value, entry.unit_code, display_unit)
        writer.writerow((
            entry.number,
            entry.note or str(entry.number),
            entry.time.isoformat(timespec="seconds"),
            number,
            unit,
            numeric_billable(entry.value, entry.unit_code, display_unit, rounding),
            entry.scale_name,
        ))
    return buffer.getvalue()


def default_filename(day):
    return f"how-heavy-{day.isoformat()}.csv"
