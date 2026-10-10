#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""Print raw reports from the first supported scale using the app's own USB code.

Usage: .venv/bin/python tools/read_scale.py [count]
"""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "how_heavy", ROOT / "src" / "__init__.py", submodule_search_locations=[str(ROOT / "src")])
_module = importlib.util.module_from_spec(_spec)
sys.modules["how_heavy"] = _module
_spec.loader.exec_module(_module)

from how_heavy.scale.backend import ScaleError, UsbBackend  # noqa: E402
from how_heavy.scale.protocol import parse_report  # noqa: E402
from how_heavy.weight import format_weight  # noqa: E402


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    try:
        backend = UsbBackend()
        scales = backend.enumerate()
    except ScaleError as err:
        print(f"{type(err).__name__}: {err}")
        return 2
    if not scales:
        print("No supported scale found.")
        return 1
    info = scales[0]
    print(f"Opening {info.name} ({info.vid:04x}:{info.pid:04x}), bus {info.bus} address {info.address}")
    try:
        handle = backend.open(info)
    except ScaleError as err:
        print(f"{type(err).__name__}: {err}")
        return 2
    try:
        for _ in range(count):
            data = handle.read(1000)
            if data is None:
                print("(timeout)")
                continue
            reading = parse_report(data)
            detail = "not a weight report" if reading is None else (
                f"status {reading.status}: {format_weight(reading.value, reading.unit_code, 'lb-oz')}")
            print(f"{data.hex(' ')}  ->  {detail}")
    finally:
        handle.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
