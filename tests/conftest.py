# SPDX-FileCopyrightText: 2026 Oakley Clark
# SPDX-License-Identifier: GPL-3.0-or-later

"""Expose src/ as the importable package `how_heavy`, matching the installed layout."""
import importlib.util
import pathlib
import sys
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_package():
    if "how_heavy" in sys.modules:
        return
    spec = importlib.util.spec_from_file_location(
        "how_heavy",
        ROOT / "src" / "__init__.py",
        submodule_search_locations=[str(ROOT / "src")],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["how_heavy"] = module
    spec.loader.exec_module(module)


_load_package()


@pytest.fixture
def wait_until():
    """Iterate the default GLib main context until `predicate()` is true."""
    from gi.repository import GLib

    def wait(predicate, timeout=2.0):
        context = GLib.MainContext.default()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            while context.pending():
                context.iteration(False)
            if predicate():
                return True
            time.sleep(0.005)
        return False

    return wait
