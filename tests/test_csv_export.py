# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from how_heavy.history.csv_export import HEADER, default_filename, to_csv

EDT = timezone(timedelta(hours=-4))


@dataclass
class Row:
    number: int
    note: str
    time: datetime
    value: Decimal
    unit_code: int = 11
    scale_name: str = "Stamps.com Model 510 5LB Scale"


def rows(text):
    return list(csv.reader(io.StringIO(text, newline="")))


def test_header_and_columns():
    entry = Row(1, "book 1", datetime(2026, 10, 5, 13, 2, 11, tzinfo=EDT), Decimal("35.4"))
    text = to_csv([entry], "lb-oz", "ounce")
    assert rows(text) == [
        list(HEADER),
        ["1", "book 1", "2026-10-05T13:02:11-04:00", "35.4", "oz", "36",
         "Stamps.com Model 510 5LB Scale"],
    ]
    assert text.startswith("#,note,time,weight,unit,billable_weight,scale\r\n")


def test_empty_note_falls_back_to_row_number():
    entry = Row(3, "", datetime(2026, 10, 5, 13, 0, tzinfo=EDT), Decimal("9.8"))
    assert rows(to_csv([entry], "oz", "off"))[1][1] == "3"


def test_billable_column_is_empty_when_rounding_is_off():
    entry = Row(1, "", datetime(2026, 10, 5, tzinfo=EDT), Decimal("9.8"))
    assert rows(to_csv([entry], "oz", "off"))[1][5] == ""


def test_weight_uses_the_selected_unit():
    entry = Row(1, "", datetime(2026, 10, 5, tzinfo=EDT), Decimal("35.4"))
    assert rows(to_csv([entry], "lb", "pound"))[1][3:6] == ["2.21", "lb", "3"]


def test_rows_are_oldest_first():
    t = datetime(2026, 10, 5, tzinfo=EDT)
    text = to_csv([Row(3, "c", t, Decimal(3)), Row(1, "a", t, Decimal(1)), Row(2, "b", t, Decimal(2))], "oz", "off")
    assert [row[1] for row in rows(text)[1:]] == ["a", "b", "c"]


def test_awkward_notes_survive_a_round_trip():
    notes = ['Book, "Vol. 1"', "line one\nline two", "Café 📦", "=SUM(A1)", "  padded  "]
    t = datetime(2026, 10, 5, tzinfo=EDT)
    entries = [Row(i + 1, note, t, Decimal("1.0")) for i, note in enumerate(notes)]
    text = to_csv(entries, "oz", "off")
    assert [row[1] for row in rows(text)[1:]] == notes
    text.encode("utf-8")  # must be encodable as UTF-8


def test_non_convertible_unit_keeps_the_scales_label():
    entry = Row(1, "", datetime(2026, 10, 5, tzinfo=EDT), Decimal("12.5"), unit_code=5)
    assert rows(to_csv([entry], "kg", "ounce"))[1][3:6] == ["12.5", "taels", ""]


def test_default_filename():
    assert default_filename(date(2026, 10, 5)) == "how-heavy-2026-10-05.csv"
